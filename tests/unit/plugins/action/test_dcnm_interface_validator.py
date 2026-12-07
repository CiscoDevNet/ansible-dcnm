"""The dcnm_interface integration checker: requested nvPairs that are wrong, missing or duplicated, full-template readbacks and the SMU 017 aliases."""

from __future__ import absolute_import, division, print_function

__metaclass__ = type

import copy
import json
import os
import pytest
import yaml

from pathlib import Path
from unittest.mock import patch
from ansible.plugins.action import ActionBase
from ansible_collections.cisco.dcnm.plugins.action.tests.integration import ndfc_interface_validate as validator
from ansible_collections.cisco.dcnm.plugins.action.tests.plugin_utils.pydantic_schemas.dcnm_interface import schemas as S
from ansible_collections.cisco.dcnm.plugins.module_utils import gie_binding_table as REG
from deepdiff import DeepDiff


# ====================================================================================================
# Formerly test_dcnm_interface_validator_r2.py
# : the dcnm_interface integration checker must detect a requested nvPair that is wrong or missing.
#
# Review 6132068174: the checker parsed both the expected data (built from the test YAML) and the readback through a
# pydantic model that silently dropped every undeclared nvPair, and its YAML -> nvPair map did not cover the registry. A
# requested ``flowcontrol_send: "on"`` read back as OFF, or not read back at all, still PASSED.
#
# Every behaviour case below runs the REAL action plugin ``ndfc_interface_validate`` (schema, expected construction, DeepDiff
# and the deepdiff post-processing): only Ansible's ``ActionBase.run`` bookkeeping is replaced, because the plugin is invoked
# outside a play. The YAML is written to a real file and loaded by the plugin's own loader. Serials and addresses are
# synthetic (documentation ranges); secrets are synthetic placeholders and must never be printed.
# ====================================================================================================
FABRIC = "r2-fabric"
SW1, SW2 = "192.0.2.11", "192.0.2.12"
SN1, SN2 = "R2SN0000001", "R2SN0000002"
TEST_DATA = {"fabric": FABRIC, "sw_sn": {SW1: SN1, SW2: SN2}}


class _Task(object):
    def __init__(self, args):
        self.args = args


def r2_run(tmp_path, config, readback, check_deleted=False, ignore_fields=None):
    """Drive the real ActionModule.run(); returns its result dict."""
    path = tmp_path / "r2_expected.yaml"
    path.write_text(yaml.safe_dump(config))
    action = object.__new__(validator.ActionModule)
    args = {"ndfc_data": readback, "test_data": TEST_DATA, "config_path": str(path), "check_deleted": check_deleted}
    if ignore_fields is not None:
        args["ignore_fields"] = ignore_fields
    action._task = _Task(args)
    with patch.object(ActionBase, "run", return_value={}):
        return action.run(task_vars={})


def r2_readback(policy, ifname, nvpairs, serial=SN1):
    nv = {"FABRIC_NAME": FABRIC}
    nv.update(nvpairs)
    return {"changed": False, "failed": False, "response": [{"policy": policy, "interfaces": [{"ifName": ifname, "serialNumber": serial, "nvPairs": nv}]}]}


def r2_eth(mode, ifname="eth1/21", **profile):
    prof = {"mode": mode}
    prof.update(profile)
    return {"name": ifname, "type": "eth", "switch": [SW1], "profile": prof}


# ============================================================================== 1. the reported reproductions
TRUNK_FC = r2_eth("trunk", flowcontrol_receive="on", flowcontrol_send="on")


def r2_trunk_readback(**nv):
    base = {"INTF_NAME": "Ethernet1/21"}
    base.update(nv)
    return r2_readback("int_trunk_host", "Ethernet1/21", base)


def test_r2_repro_send_off_must_fail(tmp_path):
    res = r2_run(tmp_path, [TRUNK_FC], r2_trunk_readback(flowcontrolReceive="on", flowcontrolSend="off"))
    assert res["failed"] is True, res["msg"]


def test_r2_repro_send_missing_must_fail(tmp_path):
    res = r2_run(tmp_path, [TRUNK_FC], r2_trunk_readback(flowcontrolReceive="on"))
    assert res["failed"] is True, res["msg"]


def test_r2_repro_control_receive_off_fails(tmp_path):
    res = r2_run(tmp_path, [TRUNK_FC], r2_trunk_readback(flowcontrolReceive="off", flowcontrolSend="on"))
    assert res["failed"] is True, res["msg"]


def test_r2_repro_control_both_correct_passes(tmp_path):
    res = r2_run(tmp_path, [TRUNK_FC], r2_trunk_readback(flowcontrolReceive="on", flowcontrolSend="on"))
    assert res["failed"] is False, res["msg"]


def test_r2_repro_ospf_cost_wrong_must_fail(tmp_path):
    cfg = r2_eth("routed", ospf_cost=10)
    res = r2_run(tmp_path, [cfg], r2_readback("int_routed_host", "Ethernet1/21", {"INTF_NAME": "Ethernet1/21", "ospfCost": "100"}))
    assert res["failed"] is True, res["msg"]


# ============================================================================== 2. coverage of the registered names

R2_KIND_OF = {"boolean": "bool", "integer": "int", "enum": "enum"}


def r2_registry_kind(row):
    if row["type"] == "struct_list":
        return row["struct_contract"]
    if row["type"] == "string":
        return "str_exact" if row.get("string_compare") == "exact" else "str_fold"
    return R2_KIND_OF[row["type"]]


def test_r2_coverage_every_registry_identity_is_mapped_or_an_explained_exception():
    unmapped, wrong = [], []
    for row in REG.BINDING_TABLE:
        ident = (row["parent_template"], row["parent_nvpair"])
        entry = S.R2_REGISTERED_BINDINGS.get(row["profile_key"])
        if entry is None:
            unmapped.append(ident)
            continue
        nvpair, kind, parents = entry
        if nvpair != row["parent_nvpair"] or S.r2_nvpair_kind(row["parent_template"], nvpair) != r2_registry_kind(row):
            wrong.append((ident, entry[:2]))
        if row["parent_template"] not in parents and ident not in S.R2_EXCEPTIONS:
            unmapped.append(ident)
        if row["parent_template"] in parents and ident in S.R2_EXCEPTIONS:
            wrong.append((ident, "listed both as mapped and as an exception"))
    assert unmapped == [] and wrong == [], (unmapped, wrong)
    for ident, reason in S.R2_EXCEPTIONS.items():
        assert reason and any((r["parent_template"], r["parent_nvpair"]) == ident for r in REG.BINDING_TABLE), ident


def test_r2_coverage_the_checker_invents_no_identity():
    registry = set((r["profile_key"], r["parent_template"]) for r in REG.BINDING_TABLE)
    checker = set((k, p) for k, (_nv, _kind, parents) in S.R2_REGISTERED_BINDINGS.items() for p in parents)
    assert checker <= registry, sorted(checker - registry)
    # 77 = 74 + enable_cdp, enable_evpn_multisite_dci_tracking and logging_event_port_link_status (SMU 017, slice 0b_37).
    # 78 = 77 + link_transmit_reset_skip (slice rs1). 80 = 78 + enable_qos and qos_policy (slice pl1).
    # 88 = 80 + enable_storm_control, storm_control_action and the six storm-control levels (slice ul1).
    # 91 = 88 + disable_lacp_suspend_individual, lacp_port_priority and lacp_rate (lot a4_3_lacp).
    # 95 = 91 + bpdu_filter, spanning_tree_link_type, enable_errdisable_acl and orphan_port (lot a4_4_stp_protection).
    # 101 = 95 + negotiate_auto, duplex, bandwidth, inherit_bandwidth, debounce_timer and debounce_linkup_timer (lot a4_5).
    # 104 = 101 + enable_vlan_mapping and vlan_mapping_entries (slice vm1) + dhcp_servers (slice dr1).
    # 107 = 104 + ipv6_addr, ipv6_mask_len and disable_ip_redirects (lot rp3). 109 = 107 + enable_pfc and queuing_policy
    # (lot rp4). 112 = 109 + enable_netflow, netflow_monitor and netflow_sampler (lot rp5).
    assert len(S.R2_REGISTERED_BINDINGS) == len(set(r["profile_key"] for r in REG.BINDING_TABLE)) == 112


def test_r2_coverage_wire_values_sensitive_names_and_parents_match_the_registry():
    wire = dict(((r["parent_template"], r["parent_nvpair"]), dict(r["wire_values"])) for r in REG.BINDING_TABLE if r.get("wire_values"))
    assert S.R2_WIRE_VALUES == wire
    assert S.R2_SENSITIVE_NVPAIRS == frozenset(r["parent_nvpair"] for r in REG.BINDING_TABLE if r.get("no_log"))
    reachable = set(S.R2_PARENT_BY_TYPE_MODE.values())
    assert set(r["parent_template"] for r in REG.BINDING_TABLE) <= reachable


# ============================================================================== 3. behaviour by family, through the real helper
R2_PARENT_YAML = {
    "int_trunk_host": ("eth", "trunk", "eth1/21", "Ethernet1/21"),
    "int_access_host": ("eth", "access", "eth1/21", "Ethernet1/21"),
    "int_routed_host": ("eth", "routed", "eth1/21", "Ethernet1/21"),
    "int_pvlan_host": ("eth", "pvlan", "eth1/21", "Ethernet1/21"),
    "int_dot1q_tunnel_host": ("eth", "dot1q", "eth1/21", "Ethernet1/21"),
    "int_port_channel_trunk_host": ("pc", "trunk", "po21", "Port-channel21"),
    "int_port_channel_access_host": ("pc", "access", "po21", "Port-channel21"),
    "int_port_channel_dot1q_tunnel_host": ("pc", "dot1q", "po21", "Port-channel21"),
    "int_port_channel_pvlan_host": ("pc", "pvlan", "po21", "Port-channel21"),
    "int_l3_port_channel": ("pc", "l3", "po21", "Port-channel21"),
    "int_vpc_peer_link_po": ("pc", "peer_link", "po1", "Port-channel1"),
    "int_vpc_uplink_access": ("vpc", "uplink_access", "vpc21", "vPC21"),
    "int_vpc_trunk_host": ("vpc", "trunk", "vpc21", "vPC21"),
    "int_vpc_access_host": ("vpc", "access", "vpc21", "vPC21"),
    "int_vpc_dot1q_tunnel": ("vpc", "dot1q", "vpc21", "vPC21"),
    "int_vpc_pvlan_host": ("vpc", "pvlan", "vpc21", "vPC21"),
    "int_subif": ("sub_int", "subint", "eth1/21.10", "Ethernet1/21.10"),
    "int_loopback": ("lo", "lo", "lo21", "Loopback21"),
    "int_vlan": ("svi", "vlan", "vlan21", "vlan21"),
}


def r2_cfg(parent, **profile):
    typ, mode, name, _full = R2_PARENT_YAML[parent]
    prof = {"mode": mode}
    prof.update(profile)
    switches = [SW1, SW2] if typ == "vpc" else [SW1]
    return {"name": name, "type": typ, "switch": switches, "profile": prof}


def r2_back(parent, nvpairs, extra_interfaces=()):
    typ, _mode, _name, full = R2_PARENT_YAML[parent]
    ident = {"PO_ID": full} if typ == "pc" else {"INTF_NAME": full}
    ident.update(nvpairs)
    rb = r2_readback(parent, full, ident, serial=(SN1 + "~" + SN2) if typ == "vpc" else SN1)
    for intf in extra_interfaces:
        rb["response"][0]["interfaces"].append(intf)
    return rb


PVLAN_GATED_FIELDS = [
    ("int_port_channel_pvlan_host", "queuing_policy", "QUEUING_POLICY", "Policy-A", "policy-a"),
    ("int_vpc_pvlan_host", "enable_pfc", "ENABLE_PFC", True, "false"),
    ("int_vpc_pvlan_host", "enable_qos", "ENABLE_QOS", True, "false"),
    ("int_vpc_pvlan_host", "qos_policy", "QOS_POLICY", "Policy-A", "policy-a"),
    ("int_vpc_pvlan_host", "queuing_policy", "QUEUING_POLICY", "Policy-A", "policy-a"),
]


@pytest.mark.parametrize("parent, key, nvpair, value, wrong", PVLAN_GATED_FIELDS)
def test_pvlan_gated_field_correct_wrong_and_missing(tmp_path, parent, key, nvpair, value, wrong):
    cfg = [r2_cfg(parent, **{key: value})]
    assert r2_run(tmp_path, cfg, r2_back(parent, {nvpair: value}))["failed"] is False
    assert r2_run(tmp_path, cfg, r2_back(parent, {nvpair: wrong}))["failed"] is True
    assert r2_run(tmp_path, cfg, r2_back(parent, {}))["failed"] is True


@pytest.mark.parametrize("parent, key, nvpair, value, wrong", PVLAN_GATED_FIELDS)
def test_pvlan_gated_field_explicit_clear_and_omission(tmp_path, parent, key, nvpair, value, wrong):
    clear = False if isinstance(value, bool) else ""
    cfg = [r2_cfg(parent, **{key: clear})]
    assert r2_run(tmp_path, cfg, r2_back(parent, {nvpair: clear}))["failed"] is False
    assert r2_run(tmp_path, cfg, r2_back(parent, {nvpair: value}))["failed"] is True
    assert r2_run(tmp_path, cfg, r2_back(parent, {}))["failed"] is True
    assert r2_run(tmp_path, [r2_cfg(parent)], r2_back(parent, {nvpair: value}))["failed"] is False


@pytest.mark.parametrize("parent, key, nvpair", [
    (parent, key, nvpair) for parent, key, nvpair, value, _wrong in PVLAN_GATED_FIELDS if isinstance(value, str)
])
def test_pvlan_policy_case_does_not_change_other_templates(tmp_path, parent, key, nvpair):
    conventional = "int_dot1q_tunnel_host"
    cfg = [r2_cfg(parent, **{key: "Policy-A"}), r2_cfg(conventional, **{key: "Policy-B"})]
    readback = r2_back(parent, {nvpair: "Policy-A"})
    readback["response"].extend(r2_back(conventional, {nvpair: "policy-b"})["response"])
    original = copy.deepcopy(readback)
    assert r2_run(tmp_path, cfg, readback)["failed"] is False
    assert readback == original
    readback["response"][0]["interfaces"][0]["nvPairs"][nvpair] = "policy-a"
    assert r2_run(tmp_path, cfg, readback)["failed"] is True


# Exact policy names are compared only when the readback entry carries the expected template. Any other template
# metadata normalizes the readback by another rule, so the entry fails even when the strings match.
PVLAN_EXACT_FIELDS = [
    ("int_port_channel_pvlan_host", "queuing_policy", "QUEUING_POLICY", "int_port_channel_trunk_host"),
    ("int_vpc_pvlan_host", "qos_policy", "QOS_POLICY", "int_vpc_trunk_host"),
    ("int_vpc_pvlan_host", "queuing_policy", "QUEUING_POLICY", "int_vpc_trunk_host"),
]
PVLAN_EXACT_VALUES = [("policy-a", "Policy-A"), ("Policy-A", "policy-a"), ("Policy-A", "Policy-A"), ("policy-a", "policy-a"), ("", "")]
_MISSING = object()


def r2_set_policy(readback, metadata, index=0):
    if metadata is _MISSING:
        del readback["response"][index]["policy"]
    else:
        readback["response"][index]["policy"] = metadata


@pytest.mark.parametrize("expected, actual", PVLAN_EXACT_VALUES)
@pytest.mark.parametrize("parent, key, nvpair, other", PVLAN_EXACT_FIELDS)
def test_pvlan_exact_name_with_the_expected_template(tmp_path, parent, key, nvpair, other, expected, actual):
    res = r2_run(tmp_path, [r2_cfg(parent, **{key: expected})], r2_back(parent, {nvpair: actual}))
    assert res["failed"] is (expected != actual)
    assert "not_compared" not in res["msg"]


@pytest.mark.parametrize("metadata", ["missing", "null", "uppercase", "unknown", "other_valid"])
@pytest.mark.parametrize("expected, actual", PVLAN_EXACT_VALUES)
@pytest.mark.parametrize("parent, key, nvpair, other", PVLAN_EXACT_FIELDS)
def test_pvlan_exact_name_without_the_expected_template_fails(tmp_path, parent, key, nvpair, other, expected, actual, metadata):
    value = {"missing": _MISSING, "null": None, "uppercase": parent.upper(), "unknown": "int_unknown_template", "other_valid": other}[metadata]
    cfg = [r2_cfg(parent, **{key: expected})]
    readback = r2_back(parent, {nvpair: actual})
    r2_set_policy(readback, value)
    original = copy.deepcopy((cfg, readback))
    res = r2_run(tmp_path, cfg, readback)
    assert (cfg, readback) == original
    assert res["failed"] is True
    _typ, _mode, _name, full = R2_PARENT_YAML[parent]
    assert full.lower() in res["msg"] and "'not_compared': ['%s']" % nvpair in res["msg"]
    assert "'expected': '%s'" % parent in res["msg"]
    # The value normalized by another template's rule is not reported as a comparison result.
    assert "'different'" not in res["msg"]


@pytest.mark.parametrize("parent, key, nvpair, other", PVLAN_EXACT_FIELDS)
def test_pvlan_template_guard_keeps_missing_and_other_differences(tmp_path, parent, key, nvpair, other):
    cfg = [r2_cfg(parent, **{key: "Policy-A", "description": "pvlan-host"})]
    readback = r2_back(parent, {"DESC": "other"})
    r2_set_policy(readback, None)
    res = r2_run(tmp_path, cfg, readback)
    assert res["failed"] is True
    assert "'missing': ['%s']" % nvpair in res["msg"] and "'DESC'" in res["msg"] and "not_compared" in res["msg"]


@pytest.mark.parametrize("parent, key, nvpair, other", PVLAN_EXACT_FIELDS)
def test_pvlan_template_guard_needs_a_requested_exact_name(tmp_path, parent, key, nvpair, other):
    readback = r2_back(parent, {nvpair: "Policy-A", "ENABLE_PFC": "true", "DESC": "pvlan-host"})
    r2_set_policy(readback, _MISSING)
    # No exact policy name requested: no template requirement, as before.
    assert r2_run(tmp_path, [r2_cfg(parent, description="pvlan-host")], readback)["failed"] is False
    if parent == "int_vpc_pvlan_host":
        assert r2_run(tmp_path, [r2_cfg(parent, enable_pfc=True)], readback)["failed"] is False
    # An ignored exact name is not compared, so it needs no template either.
    cfg = [r2_cfg(parent, **{key: "policy-a"})]
    assert r2_run(tmp_path, cfg, readback, ignore_fields=[nvpair])["failed"] is False
    assert r2_run(tmp_path, cfg, readback)["failed"] is True


@pytest.mark.parametrize("pvlan_first", [True, False])
@pytest.mark.parametrize("parent, key, nvpair, other", PVLAN_EXACT_FIELDS)
def test_pvlan_template_guard_with_conventional_interfaces(tmp_path, parent, key, nvpair, other, pvlan_first):
    cfg = [r2_cfg(parent, **{key: "Policy-A"}), r2_cfg("int_dot1q_tunnel_host", **{key: "Policy-C"})]
    entries = [r2_back(parent, {nvpair: "Policy-A"})["response"][0]]
    # Conventional readbacks keep case folding, with or without template metadata.
    entries.append(r2_back("int_dot1q_tunnel_host", {nvpair: "POLICY-C"})["response"][0])
    del entries[-1]["policy"]
    if key == "qos_policy":
        # Native vPC trunk QoS on another identity (vpc22) than the PVLAN vPC.
        trunk = r2_cfg(other, enable_qos=True, qos_policy="Policy-B")
        trunk["name"] = "vpc22"
        cfg.append(trunk)
        entry = r2_back(other, {"ENABLE_QOS": "true", "QOS_POLICY": "policy-b"})["response"][0]
        entry["interfaces"][0].update(ifName="vPC22", nvPairs=dict(entry["interfaces"][0]["nvPairs"], INTF_NAME="vPC22"))
        del entry["policy"]
        entries.append(entry)
    if not pvlan_first:
        cfg.reverse()
        entries.reverse()
    readback = {"changed": False, "failed": False, "response": entries}
    original = copy.deepcopy(readback)
    assert r2_run(tmp_path, cfg, readback)["failed"] is False
    assert readback == original
    pvlan_index = 0 if pvlan_first else len(entries) - 1
    r2_set_policy(readback, other, pvlan_index)
    res = r2_run(tmp_path, cfg, readback)
    assert res["failed"] is True and res["msg"].count("not_compared") == 1


@pytest.mark.parametrize("bad_first", [True, False])
@pytest.mark.parametrize("parent, key, nvpair, other", PVLAN_EXACT_FIELDS)
def test_pvlan_template_guard_checks_every_readback_entry(tmp_path, parent, key, nvpair, other, bad_first):
    cfg = [r2_cfg(parent, **{key: "policy-a"})]
    good = r2_back(parent, {nvpair: "policy-a"})["response"][0]
    bad = r2_back(parent, {nvpair: "Policy-A"})["response"][0]
    del bad["policy"]
    readback = {"changed": False, "failed": False, "response": [bad, good] if bad_first else [good, bad]}
    res = r2_run(tmp_path, cfg, readback)
    assert res["failed"] is True and "ambiguous_readback" in res["msg"] and "not_compared" in res["msg"]
    r2_set_policy(readback, parent, 0 if bad_first else 1)
    readback["response"][0 if bad_first else 1]["interfaces"][0]["nvPairs"][nvpair] = "policy-a"
    assert r2_run(tmp_path, cfg, readback)["failed"] is False


@pytest.mark.parametrize("metadata, failed", [("int_vpc_pvlan_host", False), (None, True)])
def test_pvlan_template_guard_with_reversed_vpc_peer_serials(tmp_path, metadata, failed):
    cfg = [r2_cfg("int_vpc_pvlan_host", queuing_policy="Policy-A")]
    readback = r2_back("int_vpc_pvlan_host", {"QUEUING_POLICY": "Policy-A"})
    readback["response"][0]["interfaces"][0]["serialNumber"] = SN2 + "~" + SN1
    r2_set_policy(readback, metadata)
    assert r2_run(tmp_path, cfg, readback)["failed"] is failed


def r2_row(profile_key, parent):
    return next(r for r in REG.BINDING_TABLE if r["profile_key"] == profile_key and r["parent_template"] == parent)


def r2_values(row):
    """(requested YAML value, the correct readback wire, a wrong readback wire) for one registry row."""
    if row["type"] == "struct_list":
        return R2_STRUCT_LIST_VALUES[row["struct_contract"]]
    if row["type"] == "boolean":
        return True, "true", "false"
    if row["type"] == "integer":
        lo = row.get("min_value", 1)
        return lo + 1, str(lo + 1), str(lo + 2)
    if row["type"] == "enum":
        values = list(row["valid_values"])
        wv = row.get("wire_values") or {}
        pick = next((v for v in values if wv.get(v, v) != v), values[0])
        other = next(v for v in values if v != pick)
        return pick, wv.get(pick, pick), wv.get(other, other)
    return "R2-Value-A", "R2-Value-A", "R2-Value-B"


# Typed lists: (requested YAML list, a stored wrapper with the same rows, a stored wrapper whose provider VLAN differs).
R2_STRUCT_LIST_VALUES = {
    "vlan_mapping_entries": (
        [{"customer_vlan": 100, "provider_vlan": 200}],
        '{"vlanMappingEntries":[{"customerVlan":"100","dot1qTunnel":"false","customerInnerVlan":"","providerVlan":"200"}]}',
        '{"vlanMappingEntries":[{"customerVlan":"100","dot1qTunnel":"false","customerInnerVlan":"","providerVlan":"201"}]}',
    ),
    "dhcp_servers": (
        [{"srvr_ip": "192.0.2.10", "srvr_vrf": "management"}],
        '{"dhcpServers":[{"srvrAddr":"192.0.2.10","srvrVrf":"management"}]}',
        '{"dhcpServers":[{"srvrAddr":"192.0.2.10","srvrVrf":"Management"}]}',
    ),
}


def r2_registry_parents(profile_key):
    """Parents a value can be requested on, from the REGISTRY (independent of the checker's own table)."""
    return sorted(r["parent_template"] for r in REG.BINDING_TABLE if r["profile_key"] == profile_key and not r.get("smu_unsupported"))


R2_ONE_PARENT_PER_KEY = sorted((k, r2_registry_parents(k)[0]) for k in set(r["profile_key"] for r in REG.BINDING_TABLE) if r2_registry_parents(k))


@pytest.mark.parametrize("key, parent", R2_ONE_PARENT_PER_KEY, ids=["%s@%s" % kp for kp in R2_ONE_PARENT_PER_KEY])
def test_r2_every_registered_key_correct_passes_wrong_and_missing_fail(tmp_path, key, parent):
    row = r2_row(key, parent)
    requested, good, bad = r2_values(row)
    nv = row["parent_nvpair"]
    cfg = [r2_cfg(parent, **{key: requested})]
    assert r2_run(tmp_path, cfg, r2_back(parent, {nv: good}))["failed"] is False
    assert r2_run(tmp_path, cfg, r2_back(parent, {nv: bad}))["failed"] is True
    res = r2_run(tmp_path, cfg, r2_back(parent, {}))
    assert res["failed"] is True and nv in res["msg"]


# Every Alpha4 interface-completion route, not one parent per key: the checker must compare each new (parent, nvPair),
# so a requested value read back wrong or not at all fails on every parent that gained it.
A4_ROUTES = sorted([
    # lot a4_1_discovery
    ("int_dot1q_tunnel_host", "lldpTransmit"), ("int_dot1q_tunnel_host", "lldpReceive"),
    ("int_l3_port_channel", "CDP_ENABLE"), ("int_l3_port_channel", "lldpTransmit"), ("int_l3_port_channel", "lldpReceive"),
    ("int_port_channel_dot1q_tunnel_host", "CDP_ENABLE"),
    # lot a4_2_l3po_dampening
    ("int_l3_port_channel", "dampening"), ("int_l3_port_channel", "dampeningHalfLife"), ("int_l3_port_channel", "dampeningReuse"),
    ("int_l3_port_channel", "dampeningSuppress"), ("int_l3_port_channel", "dampeningMaxSuppress"),
    ("int_l3_port_channel", "dampeningRestart"), ("int_l3_port_channel", "dampeningRestartPenalty"),
    # lot a4_3_lacp
    ("int_port_channel_dot1q_tunnel_host", "DISABLE_LACP_SUSPEND"), ("int_port_channel_dot1q_tunnel_host", "LACP_PORT_PRIO"),
    ("int_port_channel_dot1q_tunnel_host", "LACP_RATE"),
    # lot a4_4_stp_protection
    ("int_access_host", "BPDUFILTER_ENABLED"), ("int_access_host", "LINK_TYPE"),
    ("int_dot1q_tunnel_host", "BPDUFILTER_ENABLED"), ("int_dot1q_tunnel_host", "LINK_TYPE"),
    ("int_port_channel_access_host", "BPDUFILTER_ENABLED"), ("int_port_channel_access_host", "LINK_TYPE"),
    ("int_port_channel_dot1q_tunnel_host", "BPDUFILTER_ENABLED"), ("int_port_channel_dot1q_tunnel_host", "LINK_TYPE"),
    ("int_port_channel_trunk_host", "BPDUFILTER_ENABLED"), ("int_port_channel_trunk_host", "LINK_TYPE"),
    ("int_trunk_host", "BPDUFILTER_ENABLED"), ("int_trunk_host", "LINK_TYPE"),
    ("int_vpc_access_host", "BPDUFILTER_ENABLED"), ("int_vpc_access_host", "LINK_TYPE"),
    ("int_vpc_dot1q_tunnel", "BPDUFILTER_ENABLED"), ("int_vpc_dot1q_tunnel", "LINK_TYPE"),
    ("int_vpc_trunk_host", "BPDUFILTER_ENABLED"), ("int_vpc_trunk_host", "LINK_TYPE"),
    ("int_access_host", "ENABLE_ERRDISABLE_ACL"), ("int_dot1q_tunnel_host", "ENABLE_ERRDISABLE_ACL"),
    ("int_trunk_host", "ENABLE_ERRDISABLE_ACL"),
    ("int_dot1q_tunnel_host", "ENABLE_ORPHAN_PORT"), ("int_port_channel_dot1q_tunnel_host", "ENABLE_ORPHAN_PORT"),
    # lot a4_5_link_settings
    ("int_trunk_host", "NEGOTIATE_AUTO"), ("int_trunk_host", "BANDWIDTH"), ("int_trunk_host", "INHERIT_BW"),
    ("int_access_host", "NEGOTIATE_AUTO"), ("int_access_host", "BANDWIDTH"), ("int_access_host", "INHERIT_BW"),
    ("int_dot1q_tunnel_host", "NEGOTIATE_AUTO"), ("int_dot1q_tunnel_host", "BANDWIDTH"), ("int_dot1q_tunnel_host", "INHERIT_BW"),
    ("int_port_channel_trunk_host", "NEGOTIATE_AUTO"), ("int_port_channel_trunk_host", "BANDWIDTH"), ("int_port_channel_trunk_host", "INHERIT_BW"),
    ("int_port_channel_access_host", "NEGOTIATE_AUTO"), ("int_port_channel_access_host", "BANDWIDTH"), ("int_port_channel_access_host", "INHERIT_BW"),
    ("int_port_channel_dot1q_tunnel_host", "NEGOTIATE_AUTO"), ("int_port_channel_dot1q_tunnel_host", "BANDWIDTH"),
    ("int_port_channel_dot1q_tunnel_host", "INHERIT_BW"),
    ("int_vpc_trunk_host", "NEGOTIATE_AUTO"), ("int_vpc_trunk_host", "BANDWIDTH"), ("int_vpc_trunk_host", "INHERIT_BW"),
    ("int_vpc_access_host", "NEGOTIATE_AUTO"), ("int_vpc_access_host", "BANDWIDTH"), ("int_vpc_access_host", "INHERIT_BW"),
    ("int_vpc_dot1q_tunnel", "NEGOTIATE_AUTO"), ("int_vpc_dot1q_tunnel", "BANDWIDTH"), ("int_vpc_dot1q_tunnel", "INHERIT_BW"),
    ("int_trunk_host", "DEBOUNCE_TIMER"), ("int_trunk_host", "DEBOUNCE_LINKUP_TIMER"),
    ("int_access_host", "DEBOUNCE_TIMER"), ("int_access_host", "DEBOUNCE_LINKUP_TIMER"),
    ("int_dot1q_tunnel_host", "DEBOUNCE_TIMER"), ("int_dot1q_tunnel_host", "DEBOUNCE_LINKUP_TIMER"),
    ("int_port_channel_dot1q_tunnel_host", "PORT_DUPLEX_MODE"),
    ("int_vpc_trunk_host", "PORT_DUPLEX_MODE"),
    ("int_vpc_access_host", "PORT_DUPLEX_MODE"),
    ("int_vpc_dot1q_tunnel", "PORT_DUPLEX_MODE"),
])


@pytest.mark.parametrize("parent", ["int_port_channel_trunk_host", "int_vpc_access_host", "int_vpc_trunk_host"])
def test_r2_lacp_on_a_native_profile_is_neither_diagnosed_nor_compared(tmp_path, parent):
    """The LACP keys stay native on these profiles: a wrong readback does not fail and nothing is diagnosed, as before
    lot a4_3_lacp registered them on the dot1q-tunnel port-channel."""
    cfg = [r2_cfg(parent, lacp_rate="fast", lacp_port_priority=100, disable_lacp_suspend_individual=True)]
    back = {"LACP_RATE": "normal", "LACP_PORT_PRIO": "32768", "DISABLE_LACP_SUSPEND": "false"}
    res = r2_run(tmp_path, cfg, r2_back(parent, back))
    assert res["failed"] is False, res["msg"]


@pytest.mark.parametrize("parent, nvpair", A4_ROUTES, ids=["%s::%s" % r for r in A4_ROUTES])
def test_r2_alpha4_routes_correct_passes_wrong_and_missing_fail(tmp_path, parent, nvpair):
    row = next(r for r in REG.BINDING_TABLE if (r["parent_template"], r["parent_nvpair"]) == (parent, nvpair))
    requested, good, bad = r2_values(row)
    cfg = [r2_cfg(parent, **{row["profile_key"]: requested})]
    assert r2_run(tmp_path, cfg, r2_back(parent, {nvpair: good}))["failed"] is False
    assert r2_run(tmp_path, cfg, r2_back(parent, {nvpair: bad}))["failed"] is True
    res = r2_run(tmp_path, cfg, r2_back(parent, {}))
    assert res["failed"] is True and nvpair in res["msg"]


ACL_PARENTS = r2_registry_parents("acl_filter")


@pytest.mark.parametrize("parent", ACL_PARENTS)
def test_r2_eth_po_vpc_parents_acl_filter(tmp_path, parent):
    cfg = [r2_cfg(parent, acl_filter="R2-ACL-A")]
    assert r2_run(tmp_path, cfg, r2_back(parent, {"aclFilter": "R2-ACL-A"}))["failed"] is False
    assert r2_run(tmp_path, cfg, r2_back(parent, {"aclFilter": "r2-acl-a"}))["failed"] is True   # exact: case matters (F1)
    assert r2_run(tmp_path, cfg, r2_back(parent, {}))["failed"] is True


@pytest.mark.parametrize(
    "parent, key, nvpair, requested, back",
    [
        ("int_trunk_host", "disable_lldp_receive", "lldpReceive", False, "false"),
        ("int_trunk_host", "disable_lldp_transmit", "lldpTransmit", False, "false"),
        ("int_routed_host", "ospf_cost", "ospfCost", 0, "0"),
        ("int_trunk_host", "acl_filter", "aclFilter", "", ""),
        ("int_routed_host", "ipv6_link_local", "ipv6LinkLocal", "FE80::A1", "fe80::a1"),      # casefold
        ("int_vlan", "private_vlan_mapping", "privateVlanMapping", "2211-2212", "2211-2212"),
    ],
)
def test_r2_false_zero_empty_and_folded_values_are_requested_values(tmp_path, parent, key, nvpair, requested, back):
    cfg = [r2_cfg(parent, **{key: requested})]
    assert r2_run(tmp_path, cfg, r2_back(parent, {nvpair: back}))["failed"] is False
    assert r2_run(tmp_path, cfg, r2_back(parent, {}))["failed"] is True                      # not dropped by truthiness


def test_r2_native_readback_types_compare_as_nvpair_strings(tmp_path):
    cfg = [r2_cfg("int_routed_host", ospf_cost=10, disable_lldp_receive=True)]
    assert r2_run(tmp_path, cfg, r2_back("int_routed_host", {"ospfCost": 10, "lldpReceive": True}))["failed"] is False
    assert r2_run(tmp_path, cfg, r2_back("int_routed_host", {"ospfCost": 100, "lldpReceive": True}))["failed"] is True


def test_r2_null_is_an_omission_not_a_request(tmp_path):
    cfg = [r2_cfg("int_trunk_host", flowcontrol_receive="on", flowcontrol_send=None)]
    assert r2_run(tmp_path, cfg, r2_back("int_trunk_host", {"flowcontrolReceive": "on"}))["failed"] is False


def test_r2_enum_uses_the_parent_wire_spelling(tmp_path):
    cfg = [r2_cfg("int_routed_host", ospf_network_type="point_to_point")]
    assert r2_run(tmp_path, cfg, r2_back("int_routed_host", {"ospfNetworkType": "pointToPoint"}))["failed"] is False
    assert r2_run(tmp_path, cfg, r2_back("int_routed_host", {"ospfNetworkType": "broadcast"}))["failed"] is True


# ---- sensitive values: compared, never printed
R2_FAKE_VALUE = "R2-Synthetic-K1"


@pytest.mark.parametrize("key, nvpair, ctx", [
    ("ospf_auth_key", "OSPF_AUTH_KEY", {}),
    ("ospf_authentication_key", "ospfAuthenticationKey", {}),
])
def test_r2_sensitive_values_are_compared_and_never_printed(tmp_path, capsys, key, nvpair, ctx):
    cfg = [r2_cfg("int_routed_host", **dict(ctx, **{key: R2_FAKE_VALUE}))]
    ok = r2_run(tmp_path, cfg, r2_back("int_routed_host", {nvpair: R2_FAKE_VALUE}))
    bad = r2_run(tmp_path, cfg, r2_back("int_routed_host", {nvpair: R2_FAKE_VALUE + "-other"}))
    missing = r2_run(tmp_path, cfg, r2_back("int_routed_host", {}))
    out = capsys.readouterr().out
    assert ok["failed"] is False and bad["failed"] is True and missing["failed"] is True
    for text in (ok["msg"], bad["msg"], missing["msg"], out):
        assert R2_FAKE_VALUE not in text
    assert nvpair in bad["msg"] and S.R2_REDACTED in bad["msg"]


# ---- PVLAN lists, native/allowed and members of the PVLAN parents
def r2_wrap(key, rows):
    import json
    return json.dumps({key: [{"P_VLAN": str(p), "S_VLAN": str(s)} for p, s in rows]})


def test_r2_pvlan_eth_association_list_semantic(tmp_path):
    cfg = [r2_cfg("int_pvlan_host", pvlan_mode="host", pvlan_association=[{"primary_vlan": 2210, "secondary_vlan": 2212}])]
    good = {"PVLAN_MODE": "host", "ASSOCIATION_LIST": r2_wrap("ASSOCIATION_LIST", [(2210, 2212)])}
    assert r2_run(tmp_path, cfg, r2_back("int_pvlan_host", good))["failed"] is False
    bad = dict(good, ASSOCIATION_LIST=r2_wrap("ASSOCIATION_LIST", [(2210, 2211)]))
    assert r2_run(tmp_path, cfg, r2_back("int_pvlan_host", bad))["failed"] is True
    assert r2_run(tmp_path, cfg, r2_back("int_pvlan_host", {"PVLAN_MODE": "host"}))["failed"] is True
    assert r2_run(tmp_path, cfg, r2_back("int_pvlan_host", dict(good, PVLAN_MODE="promiscuous")))["failed"] is True


def test_r2_pvlan_po_mapping_range_native_allowed_and_members(tmp_path):
    cfg = [r2_cfg("int_port_channel_pvlan_host", pvlan_mode="trunk promiscuous", members=["eth1/30", "e1/31"],
                  pvlan_mapping=[{"primary_vlan": 2210, "secondary_vlans": "2211-2212"}], native_vlan="2301", allowed_vlans="2301,2302")]
    good = {"PVLAN_MODE": "trunk promiscuous", "MAPPING_LIST": r2_wrap("MAPPING_LIST", [(2210, 2212), (2210, 2211)]),
            "PVLAN_NATIVE_VLAN": "2301", "PVLAN_ALLOWED_VLANS": "2301-2302", "MEMBER_INTERFACES": "Ethernet1/31,Ethernet1/30"}
    assert r2_run(tmp_path, cfg, r2_back("int_port_channel_pvlan_host", good))["failed"] is False
    for k, v in (("MAPPING_LIST", r2_wrap("MAPPING_LIST", [(2210, 2211)])), ("PVLAN_ALLOWED_VLANS", "2301"),
                 ("PVLAN_NATIVE_VLAN", "2302"), ("MEMBER_INTERFACES", "Ethernet1/30")):
        assert r2_run(tmp_path, cfg, r2_back("int_port_channel_pvlan_host", dict(good, **{k: v})))["failed"] is True, k
    assert "NATIVE_VLAN" not in S.DcnmInterfaceQuerySchema.yaml_config_to_dict(cfg, FABRIC)["response"][0]["interfaces"][0]["nvPairs"]


def test_r2_pvlan_vpc_per_peer_native_allowed_and_registered_companion(tmp_path):
    cfg = [r2_cfg("int_vpc_pvlan_host", pvlan_mode="trunk secondary", pvlan_association=[{"primary_vlan": 2210, "secondary_vlan": 2212}],
                  peer1_native_vlan="2301", peer2_native_vlan="2302", peer1_allowed_vlans="2301", peer2_allowed_vlans="2302",
                  disable_qos_stats=True)]
    good = {"PVLAN_MODE": "trunk secondary", "ASSOCIATION_LIST": r2_wrap("ASSOCIATION_LIST", [(2210, 2212)]),
            "PEER1_PVLAN_NATIVE_VLAN": "2301", "PEER2_PVLAN_NATIVE_VLAN": "2302", "PEER1_PVLAN_ALLOWED_VLANS": "2301",
            "PEER2_PVLAN_ALLOWED_VLANS": "2302", "qosStatsSuppressed": "true"}
    assert r2_run(tmp_path, cfg, r2_back("int_vpc_pvlan_host", good))["failed"] is False
    swapped = dict(good, PEER1_PVLAN_NATIVE_VLAN="2302", PEER2_PVLAN_NATIVE_VLAN="2301")
    assert r2_run(tmp_path, cfg, r2_back("int_vpc_pvlan_host", swapped))["failed"] is True
    assert r2_run(tmp_path, cfg, r2_back("int_vpc_pvlan_host", dict(good, qosStatsSuppressed="false")))["failed"] is True


# ============================================================================== 4. no false failures, identity, deleted, diagnostics
def test_r2_unrequested_nvpairs_and_controller_metadata_do_not_fail(tmp_path):
    cfg = [r2_cfg("int_trunk_host", flowcontrol_send="on")]
    back = r2_back("int_trunk_host", {"flowcontrolSend": "on", "flowcontrolReceive": "off", "lldpReceive": "true", "ospfCost": 1,
                                      "SOME_FUTURE_KEY": "x", "POLICY_ID": "POLICY-0", "PRIORITY": 500})
    back["response"][0]["interfaces"][0]["deleteReason"] = None
    back["extra_top_level"] = {"anything": True}
    assert r2_run(tmp_path, cfg, back)["failed"] is False


def test_r2_values_are_never_matched_across_interfaces(tmp_path):
    cfg = [r2_eth("trunk", "eth1/21", flowcontrol_send="on"), r2_eth("trunk", "eth1/22", flowcontrol_send="off")]
    swapped = {"changed": False, "failed": False, "response": [{"policy": "int_trunk_host", "interfaces": [
        {"ifName": "Ethernet1/21", "serialNumber": SN1, "nvPairs": {"FABRIC_NAME": FABRIC, "INTF_NAME": "Ethernet1/21", "flowcontrolSend": "off"}},
        {"ifName": "Ethernet1/22", "serialNumber": SN1, "nvPairs": {"FABRIC_NAME": FABRIC, "INTF_NAME": "Ethernet1/22", "flowcontrolSend": "on"}}]}]}
    res = r2_run(tmp_path, cfg, swapped)
    assert res["failed"] is True and "ethernet1/21" in res["msg"] and "ethernet1/22" in res["msg"]


def test_r2_vpc_identity_needs_both_peers_in_any_order(tmp_path):
    cfg = [r2_cfg("int_vpc_trunk_host", acl_filter="R2-ACL-A")]
    back = r2_back("int_vpc_trunk_host", {"aclFilter": "R2-ACL-A"})
    back["response"][0]["interfaces"][0]["serialNumber"] = SN2 + "~" + SN1
    assert r2_run(tmp_path, cfg, back)["failed"] is False
    back["response"][0]["interfaces"][0]["serialNumber"] = SN1
    res = r2_run(tmp_path, cfg, back)
    assert res["failed"] is True and "not found" in res["msg"]


def test_r2_requested_interface_absent_fails(tmp_path):
    res = r2_run(tmp_path, [r2_eth("trunk", "eth1/23", flowcontrol_send="on")], r2_trunk_readback(flowcontrolSend="on"))
    assert res["failed"] is True and "not found" in res["msg"]


@pytest.mark.parametrize("parent, key, value, reason", [
    ("int_routed_host", "acl_filter", "R2-ACL-A", "not a registered field of the expected parent int_routed_host"),
    ("int_port_channel_trunk_host", "enable_vpc_peer_link", True, "smu_unsupported"),
])
def test_r2_unrepresentable_requests_are_diagnosed_never_passed(tmp_path, parent, key, value, reason):
    nv = S.R2_REGISTERED_BINDINGS[key][0]
    res = r2_run(tmp_path, [r2_cfg(parent, **{key: value})], r2_back(parent, {nv: S._r2_native(value)}))
    assert res["failed"] is True and "cannot be validated" in res["msg"] and key in res["msg"] and reason in res["msg"], res["msg"]


# ---- native ingress QoS of the ordinary parents
# The parents whose module payload sends ENABLE_QOS / QOS_POLICY: dcnm_intf_get_eth_payload (trunk, access, routed),
# dcnm_intf_set_qos_nv_pairs (pc trunk, access, l3, dot1q), dcnm_intf_get_vpc_payload (vpc trunk, access, dot1q) and the
# PVLAN companions (interface_pvlan COMPANIONS and VPC_NATIVE_COMPANIONS).
NATIVE_QOS_PARENTS = sorted((
    "int_trunk_host", "int_access_host", "int_routed_host", "int_pvlan_host",
    "int_port_channel_trunk_host", "int_port_channel_access_host", "int_l3_port_channel", "int_port_channel_dot1q_tunnel_host",
    "int_vpc_trunk_host", "int_vpc_access_host", "int_vpc_dot1q_tunnel",
))
# int_dot1q_tunnel_host left this list when lot rp4 registered its QoS keys (test_r2_registered_qos_parents_keep_the_passthrough).
NO_QOS_PARENTS = ["int_port_channel_pvlan_host", "int_subif", "int_loopback", "int_vlan"]


def test_r2_native_qos_parents_are_the_module_payload_families():
    assert sorted(S.R2_NATIVE_QOS_PARENTS) == NATIVE_QOS_PARENTS
    assert set(S.R2_NATIVE_QOS_PARENTS) <= set(S.R2_PARENT_BY_TYPE_MODE.values())
    for key in S.R2_NATIVE_QOS_KEYS:
        assert not set(S.R2_REGISTERED_BINDINGS[key][2]) & set(S.R2_NATIVE_QOS_PARENTS), key


@pytest.mark.parametrize("parent", NATIVE_QOS_PARENTS)
def test_r2_native_qos_correct_passes_wrong_and_missing_fail(tmp_path, parent):
    cfg = [r2_cfg(parent, enable_qos=True, qos_policy="R2-QOS-A")]
    assert r2_run(tmp_path, cfg, r2_back(parent, {"ENABLE_QOS": "true", "QOS_POLICY": "R2-QOS-A"}))["failed"] is False
    assert r2_run(tmp_path, cfg, r2_back(parent, {"ENABLE_QOS": True, "QOS_POLICY": "r2-qos-a"}))["failed"] is False
    assert r2_run(tmp_path, cfg, r2_back(parent, {"ENABLE_QOS": "true", "QOS_POLICY": "R2-QOS-B"}))["failed"] is True
    assert r2_run(tmp_path, cfg, r2_back(parent, {"ENABLE_QOS": "false", "QOS_POLICY": "R2-QOS-A"}))["failed"] is True
    res = r2_run(tmp_path, cfg, r2_back(parent, {}))
    assert res["failed"] is True and "ENABLE_QOS" in res["msg"] and "QOS_POLICY" in res["msg"], res["msg"]


@pytest.mark.parametrize("parent", NATIVE_QOS_PARENTS)
def test_r2_native_qos_enable_alone_and_disabled_empty_name(tmp_path, parent):
    enable_only = [r2_cfg(parent, enable_qos=True)]
    assert r2_run(tmp_path, enable_only, r2_back(parent, {"ENABLE_QOS": "true", "QOS_POLICY": ""}))["failed"] is False
    assert r2_run(tmp_path, enable_only, r2_back(parent, {"ENABLE_QOS": "false"}))["failed"] is True
    disabled = [r2_cfg(parent, enable_qos=False, qos_policy="")]
    assert r2_run(tmp_path, disabled, r2_back(parent, {"ENABLE_QOS": "false", "QOS_POLICY": ""}))["failed"] is False
    assert r2_run(tmp_path, disabled, r2_back(parent, {"ENABLE_QOS": "true", "QOS_POLICY": ""}))["failed"] is True
    assert r2_run(tmp_path, disabled, r2_back(parent, {"ENABLE_QOS": "false", "QOS_POLICY": "R2-QOS-A"}))["failed"] is True


@pytest.mark.parametrize("parent, profile, reason", [
    ("int_port_channel_trunk_host", {"qos_policy": "R2-QOS-A"}, "only with enable_qos true"),
    ("int_port_channel_trunk_host", {"enable_qos": False, "qos_policy": "R2-QOS-A"}, "only with enable_qos true"),
    ("int_vpc_trunk_host", {"qos_policy": "R2-QOS-A"}, "only with enable_qos true"),
    ("int_vpc_trunk_host", {"enable_qos": False, "qos_policy": "R2-QOS-A"}, "only with enable_qos true"),
    ("int_pvlan_host", {"enable_qos": False, "qos_policy": "R2-QOS-A"}, "refuses a policy name with enable_qos false"),
    ("int_vpc_pvlan_host", {"enable_qos": False, "qos_policy": "R2-QOS-A"}, "refuses a policy name with enable_qos false"),
])
def test_r2_native_qos_policy_the_module_does_not_send_is_diagnosed(tmp_path, parent, profile, reason):
    res = r2_run(tmp_path, [r2_cfg(parent, **profile)], r2_back(parent, {"ENABLE_QOS": "false", "QOS_POLICY": ""}))
    assert res["failed"] is True and "'qos_policy' (QOS_POLICY) cannot be validated" in res["msg"], res["msg"]
    assert reason in res["msg"] and "R2-QOS-A" not in res["msg"]


@pytest.mark.parametrize("parent", ["int_pvlan_host", "int_vpc_pvlan_host"])
def test_r2_native_qos_pvlan_policy_with_enable_omitted_is_compared(tmp_path, parent):
    # Under merged the PVLAN builders keep the stored enable_qos and send the new name.
    cfg = [r2_cfg(parent, qos_policy="R2-QOS-NEW")]
    assert r2_run(tmp_path, cfg, r2_back(parent, {"ENABLE_QOS": "true", "QOS_POLICY": "R2-QOS-NEW"}))["failed"] is False
    assert r2_run(tmp_path, cfg, r2_back(parent, {"ENABLE_QOS": "true", "QOS_POLICY": "R2-QOS-OLD"}))["failed"] is True
    res = r2_run(tmp_path, cfg, r2_back(parent, {"ENABLE_QOS": "true"}))
    assert res["failed"] is True and "QOS_POLICY" in res["msg"], res["msg"]


@pytest.mark.parametrize("parent", NO_QOS_PARENTS)
def test_r2_qos_on_a_parent_without_native_qos_stays_diagnosed(tmp_path, parent):
    res = r2_run(tmp_path, [r2_cfg(parent, enable_qos=True)], r2_back(parent, {"ENABLE_QOS": "true"}))
    assert res["failed"] is True and "not a registered field of the expected parent %s" % parent in res["msg"], res["msg"]


@pytest.mark.parametrize("parent", ["int_dot1q_tunnel_host", "int_vpc_peer_link_po", "int_vpc_uplink_access"])
def test_r2_registered_qos_parents_keep_the_passthrough(tmp_path, parent):
    cfg = [r2_cfg(parent, enable_qos=False, qos_policy="R2-QOS-A")]
    assert r2_run(tmp_path, cfg, r2_back(parent, {"ENABLE_QOS": "false", "QOS_POLICY": "R2-QOS-A"}))["failed"] is False
    assert r2_run(tmp_path, cfg, r2_back(parent, {"ENABLE_QOS": "false", "QOS_POLICY": ""}))["failed"] is True


# ---- native CDP of the ordinary parents
# The parents whose module payload sends CDP_ENABLE: dcnm_intf_get_eth_payload (trunk, access, dot1q),
# dcnm_intf_get_pc_payload (trunk, access), dcnm_intf_get_vpc_payload (trunk, access, dot1q) and the PVLAN companions
# (interface_pvlan COMPANIONS, PO_NATIVE_COMPANIONS and VPC_NATIVE_COMPANIONS). int_routed_host keeps its registry row.
NATIVE_CDP_PARENTS = sorted((
    "int_trunk_host", "int_access_host", "int_dot1q_tunnel_host", "int_pvlan_host",
    "int_port_channel_trunk_host", "int_port_channel_access_host", "int_port_channel_pvlan_host",
    "int_vpc_trunk_host", "int_vpc_access_host", "int_vpc_dot1q_tunnel", "int_vpc_pvlan_host",
))
# The routed and dot1q-tunnel port-channels left this list with lot a4_1_discovery: CDP is registered on both, so a
# requested value is compared (test_r2_every_registered_key_correct_passes_wrong_and_missing_fail and the cases below).
NO_CDP_PARENTS = ["int_vpc_peer_link_po", "int_vpc_uplink_access", "int_subif", "int_loopback", "int_vlan"]
REGISTERED_CDP_PO_PARENTS = ["int_l3_port_channel", "int_port_channel_dot1q_tunnel_host"]


def test_r2_native_cdp_parents_are_the_module_payload_families():
    assert sorted(S.R2_NATIVE_CDP_PARENTS) == NATIVE_CDP_PARENTS
    assert set(S.R2_NATIVE_CDP_PARENTS) <= set(S.R2_PARENT_BY_TYPE_MODE.values())
    assert not set(S.R2_REGISTERED_BINDINGS["enable_cdp"][2]) & set(S.R2_NATIVE_CDP_PARENTS)


@pytest.mark.parametrize("parent", NATIVE_CDP_PARENTS)
@pytest.mark.parametrize("requested, good, bad", [(True, "true", "false"), (False, "false", "true")], ids=["true", "false"])
def test_r2_native_cdp_correct_passes_wrong_and_missing_fail(tmp_path, parent, requested, good, bad):
    cfg = [r2_cfg(parent, enable_cdp=requested)]
    assert r2_run(tmp_path, cfg, r2_back(parent, {"CDP_ENABLE": good}))["failed"] is False
    assert r2_run(tmp_path, cfg, r2_back(parent, {"CDP_ENABLE": requested}))["failed"] is False
    assert r2_run(tmp_path, cfg, r2_back(parent, {"CDP_ENABLE": bad}))["failed"] is True
    res = r2_run(tmp_path, cfg, r2_back(parent, {}))
    assert res["failed"] is True and "CDP_ENABLE" in res["msg"], res["msg"]


def test_r2_native_cdp_null_is_an_omission(tmp_path):
    assert r2_run(tmp_path, [r2_cfg("int_trunk_host", enable_cdp=None)], r2_back("int_trunk_host", {}))["failed"] is False


@pytest.mark.parametrize("parent", NO_CDP_PARENTS)
def test_r2_cdp_on_a_parent_without_native_cdp_stays_diagnosed(tmp_path, parent):
    res = r2_run(tmp_path, [r2_cfg(parent, enable_cdp=False)], r2_back(parent, {"CDP_ENABLE": "false"}))
    assert res["failed"] is True, res["msg"]
    assert "'enable_cdp' (CDP_ENABLE) cannot be validated - not a registered field of the expected parent %s" % parent in res["msg"]


@pytest.mark.parametrize("parent", REGISTERED_CDP_PO_PARENTS)
def test_r2_registered_cdp_on_the_routed_and_dot1q_port_channels_is_compared(tmp_path, parent):
    cfg = [r2_cfg(parent, enable_cdp=False)]
    assert r2_run(tmp_path, cfg, r2_back(parent, {"CDP_ENABLE": "false"}))["failed"] is False
    assert r2_run(tmp_path, cfg, r2_back(parent, {"CDP_ENABLE": "true"}))["failed"] is True
    res = r2_run(tmp_path, cfg, r2_back(parent, {}))
    assert res["failed"] is True and "CDP_ENABLE" in res["msg"], res["msg"]


# ---- the shared QoS and STP keys on the ToR-uplink parent; the one-parent-per-key test selects another parent for them
UPLINK = "int_vpc_uplink_access"
UPLINK_SHARED_CASES = [
    ("enable_qos", True, "ENABLE_QOS", "true", "false"),
    ("qos_policy", "UL-QOS", "QOS_POLICY", "UL-QOS", "OTHER"),
    ("disable_qos_stats", True, "qosStatsSuppressed", "true", "false"),
    ("spanning_tree_port_type", "network", "spanningTreePortType", "network", "no"),
]


@pytest.mark.parametrize("key, requested, nv, good, bad", UPLINK_SHARED_CASES, ids=[c[0] for c in UPLINK_SHARED_CASES])
def test_r2_uplink_shared_qos_and_stp_keys_correct_passes_wrong_and_missing_fail(tmp_path, key, requested, nv, good, bad):
    assert r2_row(key, UPLINK)["parent_nvpair"] == nv
    cfg = [r2_cfg(UPLINK, **{key: requested})]
    assert r2_run(tmp_path, cfg, r2_back(UPLINK, {nv: good}))["failed"] is False
    assert r2_run(tmp_path, cfg, r2_back(UPLINK, {nv: bad}))["failed"] is True
    res = r2_run(tmp_path, cfg, r2_back(UPLINK, {}))
    assert res["failed"] is True and nv in res["msg"], res["msg"]


def test_r2_upstream_eth_merge_template_qos_is_compared(tmp_path):
    import jinja2
    path = Path(__file__).resolve().parents[3] / "integration/targets/dcnm_interface/templates/dcnm_eth/merge_conf.j2"
    env = jinja2.Environment(undefined=jinja2.StrictUndefined)
    env.filters["bool"] = bool
    common = dict(("eth_intf%d" % n, "Ethernet1/%d" % n) for n in range(7, 12))
    common.update(switch1=SW1, deploy=False)
    config = yaml.safe_load(env.from_string(path.read_text()).render(test_data_common=common))
    diagnostics = []
    expected = S.DcnmInterfaceQuerySchema.yaml_config_to_dict(config, FABRIC, TEST_DATA["sw_sn"], diagnostics=diagnostics)
    assert diagnostics == []
    qos = dict((i["interfaces"][0]["ifName"], i["interfaces"][0]["nvPairs"].get("ENABLE_QOS")) for i in expected["response"])
    assert qos["Ethernet1/7"] == "true" and qos["Ethernet1/8"] == "true", qos


def test_r2_unknown_parent_is_diagnosed(tmp_path):
    cfg = [r2_eth("dot1q", flowcontrol_send="on")]
    res = r2_run(tmp_path, cfg, r2_trunk_readback(flowcontrolSend="on"))
    assert res["failed"] is True and "flowcontrol_send" in res["msg"], res["msg"]


def test_r2_yaml_config_to_dict_raises_without_a_diagnostics_list():
    with pytest.raises(ValueError, match="cannot be validated"):
        S.DcnmInterfaceQuerySchema.yaml_config_to_dict([r2_cfg("int_routed_host", acl_filter="R2-ACL-A")], FABRIC)


@pytest.mark.parametrize("present, failed", [(False, False), (True, True)])
def test_r2_check_deleted_partial_is_unchanged_even_with_an_unrepresentable_field(tmp_path, present, failed):
    cfg = [r2_cfg("int_routed_host", acl_filter="R2-ACL-A")]          # unrepresentable, but deletion only checks identity
    back = r2_back("int_routed_host", {}) if present else {"changed": False, "failed": False, "response": []}
    assert r2_run(tmp_path, cfg, back, check_deleted=True)["failed"] is failed


def test_r2_check_deleted_full_delete_unchanged(tmp_path):
    action = object.__new__(validator.ActionModule)
    empty = {"changed": False, "failed": False, "response": []}
    action._task = _Task({"ndfc_data": empty, "test_data": TEST_DATA, "config_path": "", "check_deleted": True})
    with patch.object(ActionBase, "run", return_value={}):
        assert action.run(task_vars={})["failed"] is False
    action._task = _Task({"ndfc_data": r2_back("int_trunk_host", {}), "test_data": TEST_DATA, "config_path": "", "check_deleted": True})
    with patch.object(ActionBase, "run", return_value={}):
        assert action.run(task_vars={})["failed"] is True


# ---- legacy controls
def test_r2_legacy_fields_still_compared(tmp_path):
    cfg = [r2_cfg("int_vpc_access_host", description="R2 legacy", mtu="jumbo", peer1_members=["Ethernet1/40"], peer2_members=["Ethernet1/40"],
                  peer1_pcid=21, peer2_pcid=21, admin_state=False)]
    good = {"DESC": "R2 legacy", "MTU": "jumbo", "PEER1_MEMBER_INTERFACES": "Ethernet1/40", "PEER2_MEMBER_INTERFACES": "Ethernet1/40",
            "PEER1_PCID": "21", "PEER2_PCID": "21", "ADMIN_STATE": "false", "CDP_ENABLE": "true"}
    assert r2_run(tmp_path, cfg, r2_back("int_vpc_access_host", good))["failed"] is False
    assert r2_run(tmp_path, cfg, r2_back("int_vpc_access_host", dict(good, DESC="other")))["failed"] is True
    assert r2_run(tmp_path, cfg, r2_back("int_vpc_access_host", dict(good, ADMIN_STATE="true")))["failed"] is True


def test_r2_legacy_empty_config_path_without_check_deleted_still_fails(tmp_path):
    action = object.__new__(validator.ActionModule)
    action._task = _Task({"ndfc_data": r2_back("int_trunk_host", {}), "test_data": TEST_DATA, "config_path": ""})
    with patch.object(ActionBase, "run", return_value={}):
        assert action.run(task_vars={})["failed"] is True


# ====================================================================================================
# Formerly test_dcnm_interface_validator_r2_duplicates.py
# Integration review: several readback entries for ONE interface identity must not make the verdict order dependent.
#
# The R2 checker compares per identity (sorted serial tuple + ifName). Its first version kept only the first readback entry of an
# identity, so two contradictory entries passed or failed depending on their order. Every entry must now hold the requested values.
# Identical duplicates, entries that differ only in nvPairs the test did not request, and the same interface name on another switch
# (a different identity) are not conflicts and still pass. Runs the REAL action plugin through the R2 harness. NOT LIVE.
# ====================================================================================================
R2DUP_CFG = [r2_eth("trunk", flowcontrol_send="on")]
R2DUP_ON = {"INTF_NAME": "Ethernet1/21", "flowcontrolSend": "on"}
R2DUP_OFF = {"INTF_NAME": "Ethernet1/21", "flowcontrolSend": "off"}
R2DUP_NONE = {"INTF_NAME": "Ethernet1/21"}


def r2dup_intf(nvpairs, ifname="Ethernet1/21", serial=SN1):
    nv = {"FABRIC_NAME": FABRIC}
    nv.update(nvpairs)
    return {"ifName": ifname, "serialNumber": serial, "nvPairs": nv}


def r2dup_readback(*interfaces, one_policy=False):
    if one_policy:
        return {"changed": False, "failed": False, "response": [{"policy": "int_trunk_host", "interfaces": list(interfaces)}]}
    return {"changed": False, "failed": False, "response": [{"policy": "int_trunk_host", "interfaces": [i]} for i in interfaces]}


@pytest.mark.parametrize("first, second", [(R2DUP_ON, R2DUP_OFF), (R2DUP_OFF, R2DUP_ON), (R2DUP_ON, R2DUP_NONE), (R2DUP_NONE, R2DUP_ON)])
@pytest.mark.parametrize("one_policy", [False, True])
def test_r2dup_contradictory_entries_fail_in_either_order(tmp_path, first, second, one_policy):
    res = r2_run(tmp_path, R2DUP_CFG, r2dup_readback(r2dup_intf(first), r2dup_intf(second), one_policy=one_policy))
    assert res["failed"] is True, res["msg"]
    assert "ambiguous_readback" in res["msg"]


def test_r2dup_an_ifname_case_variant_is_the_same_identity(tmp_path):
    res = r2_run(tmp_path, R2DUP_CFG, r2dup_readback(r2dup_intf(R2DUP_ON), r2dup_intf(R2DUP_OFF, ifname="ethernet1/21")))
    assert res["failed"] is True, res["msg"]


def test_r2dup_identical_entries_are_not_a_conflict(tmp_path):
    res = r2_run(tmp_path, R2DUP_CFG, r2dup_readback(r2dup_intf(R2DUP_ON), r2dup_intf(R2DUP_ON)))
    assert res["failed"] is False, res["msg"]


def test_r2dup_entries_differing_only_in_unrequested_nvpairs_are_not_a_conflict(tmp_path):
    rb = r2dup_readback(r2dup_intf(dict(R2DUP_ON, MTU="jumbo")), r2dup_intf(dict(R2DUP_ON, MTU="default")))
    assert r2_run(tmp_path, R2DUP_CFG, rb)["failed"] is False


def test_r2dup_the_same_name_on_another_switch_is_another_identity(tmp_path):
    rb = r2dup_readback(r2dup_intf(R2DUP_ON), r2dup_intf(R2DUP_OFF, serial=SN2))
    assert r2_run(tmp_path, R2DUP_CFG, rb)["failed"] is False


def test_r2dup_two_wrong_entries_still_fail(tmp_path):
    res = r2_run(tmp_path, R2DUP_CFG, r2dup_readback(r2dup_intf(R2DUP_OFF), r2dup_intf(R2DUP_OFF)))
    assert res["failed"] is True


def test_r2dup_a_single_entry_keeps_the_plain_difference_report(tmp_path):
    res = r2_run(tmp_path, R2DUP_CFG, r2dup_readback(r2dup_intf(R2DUP_OFF)))
    assert res["failed"] is True
    assert "ambiguous_readback" not in res["msg"] and "flowcontrolSend" in res["msg"]


R2DUP_FAKE_VALUE = "R2-Synthetic-D1"


def test_r2dup_conflicting_sensitive_values_are_reported_redacted(tmp_path, capsys):
    cfg = [r2_cfg("int_routed_host", ospf_authentication_key=R2DUP_FAKE_VALUE)]
    good = r2_back("int_routed_host", {"ospfAuthenticationKey": R2DUP_FAKE_VALUE})
    bad = r2_back("int_routed_host", {"ospfAuthenticationKey": R2DUP_FAKE_VALUE + "-other"})
    for entries in ((good, bad), (bad, good)):
        rb = {"changed": False, "failed": False, "response": entries[0]["response"] + entries[1]["response"]}
        res = r2_run(tmp_path, cfg, rb)
        out = capsys.readouterr().out
        assert res["failed"] is True and "ambiguous_readback" in res["msg"]
        assert R2DUP_FAKE_VALUE not in res["msg"] and R2DUP_FAKE_VALUE not in out
        assert "ospfAuthenticationKey" in res["msg"] and S.R2_REDACTED in res["msg"]


# ====================================================================================================
# Formerly test_dcnm_interface_validator_017_aliases.py
# SMU 017: the integration checker must validate the documented OSPF boolean aliases against the 017 mode nvPairs.
#
# ``ospf_bfd`` (loopback, subinterface) and ``ospf_passive_interface`` (subinterface) are not registry identities since SMU
# 4.3.1.0175006017 replaced their nvPairs with ``ospfBfdMode`` and ``ospfPassiveMode``, but the module still accepts both as
# input: true means enable or passive, false means no local override (``noChange``), never the explicit ``disable`` or
# ``noPassive``. The checker builds its expected nvPairs from the registered keys, so an alias used to be skipped without a
# diagnosis and a test YAML requesting ``ospf_bfd: true`` passed against any readback.
#
# Every case runs the REAL action plugin ``ndfc_interface_validate`` (the repository's r2_cfg / r2_back / r2_run helpers). The
# first group is the reproducer of the review finding: a correct readback passes, a wrong and a missing one fail. Serials and
# addresses are synthetic.
# ====================================================================================================
LO, SUB, ROUTED, SVI = "int_loopback", "int_subif", "int_routed_host", "int_vlan"
# (parent, nvPair, alias key, mode key, positive mode word, explicit negative mode word, positive wire, negative wire)
FIELDS = [
    (LO, "ospfBfdMode", "ospf_bfd", "ospf_bfd_mode", "enable", "disable", "enable", "disable"),
    (SUB, "ospfBfdMode", "ospf_bfd", "ospf_bfd_mode", "enable", "disable", "enable", "disable"),
    (SUB, "ospfPassiveMode", "ospf_passive_interface", "ospf_passive_mode", "passive", "no_passive", "passive", "noPassive"),
]
IDS = ["%s-%s" % (f[0], f[2]) for f in FIELDS]


def run(tmp_path, parent, profile, readback):
    return r2_run(tmp_path, [r2_cfg(parent, **profile)], r2_back(parent, readback))


def readbacks(tmp_path, parent, profile, nvpair, good, bad_values):
    """(correct readback result, [wrong readback results], missing readback result)."""
    ok = run(tmp_path, parent, profile, {nvpair: good})
    wrong = [run(tmp_path, parent, profile, {nvpair: b}) for b in bad_values]
    missing = run(tmp_path, parent, profile, {})
    return ok, wrong, missing


# ------------------------------------------------------------------ the finding: an alias is checked against the readback
@pytest.mark.parametrize("parent,nvpair,alias,mode,pos,neg,pos_wire,neg_wire", FIELDS, ids=IDS)
def test_alias_true_is_checked_against_the_positive_mode(tmp_path, parent, nvpair, alias, mode, pos, neg, pos_wire, neg_wire):
    ok, wrong, missing = readbacks(tmp_path, parent, {alias: True}, nvpair, pos_wire, [neg_wire, "noChange"])
    assert ok["failed"] is False, ok.get("msg")
    assert all(w["failed"] is True for w in wrong), "a wrong readback passed for %s: true" % alias
    assert missing["failed"] is True, "a missing readback passed for %s: true" % alias


@pytest.mark.parametrize("parent,nvpair,alias,mode,pos,neg,pos_wire,neg_wire", FIELDS, ids=IDS)
def test_alias_false_means_no_change_not_the_explicit_negative(tmp_path, parent, nvpair, alias, mode, pos, neg, pos_wire, neg_wire):
    ok, wrong, missing = readbacks(tmp_path, parent, {alias: False}, nvpair, "noChange", [neg_wire, pos_wire])
    assert ok["failed"] is False, ok.get("msg")
    assert wrong[0]["failed"] is True, "false must not be satisfied by the explicit %s" % neg_wire
    assert wrong[1]["failed"] is True
    assert missing["failed"] is True, "a missing readback passed for %s: false" % alias


# ------------------------------------------------------------------ the mode keys stay checked (controls)
@pytest.mark.parametrize("parent,nvpair,alias,mode,pos,neg,pos_wire,neg_wire", FIELDS, ids=IDS)
@pytest.mark.parametrize("word,wire", [("pos", None), ("neg", None), ("no_change", "noChange")])
def test_mode_keys_are_checked(tmp_path, parent, nvpair, alias, mode, pos, neg, pos_wire, neg_wire, word, wire):
    requested = {"pos": pos, "neg": neg, "no_change": "no_change"}[word]
    good = {"pos": pos_wire, "neg": neg_wire, "no_change": "noChange"}[word]
    others = [w for w in (pos_wire, neg_wire, "noChange") if w != good]
    ok, wrong, missing = readbacks(tmp_path, parent, {mode: requested}, nvpair, good, others)
    assert ok["failed"] is False, ok.get("msg")
    assert all(w["failed"] is True for w in wrong)
    assert missing["failed"] is True


# ------------------------------------------------------------------ both spellings in one profile
@pytest.mark.parametrize("parent,nvpair,alias,mode,pos,neg,pos_wire,neg_wire", FIELDS, ids=IDS)
def test_agreeing_spellings_are_checked_once(tmp_path, parent, nvpair, alias, mode, pos, neg, pos_wire, neg_wire):
    profile = {alias: True, mode: pos}
    ok, wrong, missing = readbacks(tmp_path, parent, profile, nvpair, pos_wire, [neg_wire, "noChange"])
    assert ok["failed"] is False, ok.get("msg")
    assert all(w["failed"] is True for w in wrong)
    assert missing["failed"] is True


@pytest.mark.parametrize("parent,nvpair,alias,mode,pos,neg,pos_wire,neg_wire", FIELDS, ids=IDS)
@pytest.mark.parametrize("alias_value,mode_word", [(True, "no_change"), (False, "positive")])
def test_conflicting_spellings_are_diagnosed_never_ignored(tmp_path, parent, nvpair, alias, mode, pos, neg, pos_wire, neg_wire,
                                                           alias_value, mode_word):
    mode_value = pos if mode_word == "positive" else "no_change"
    for readback in ({nvpair: pos_wire}, {nvpair: "noChange"}, {}):
        res = run(tmp_path, parent, {alias: alias_value, mode: mode_value}, readback)
        assert res["failed"] is True, "a conflicting pair was accepted"
        assert "cannot be validated" in res["msg"] and alias in res["msg"] and mode in res["msg"], res["msg"]


# ------------------------------------------------------------------ input the module refuses is diagnosed, not skipped
@pytest.mark.parametrize("bad", ["yes-please", 1, None])
@pytest.mark.parametrize("parent,nvpair,alias,mode,pos,neg,pos_wire,neg_wire", FIELDS, ids=IDS)
def test_a_non_boolean_alias_is_diagnosed_without_echoing_it(tmp_path, parent, nvpair, alias, mode, pos, neg, pos_wire, neg_wire,
                                                             bad):
    res = run(tmp_path, parent, {alias: bad}, {nvpair: pos_wire})
    assert res["failed"] is True
    assert "cannot be validated" in res["msg"] and alias in res["msg"] and "boolean" in res["msg"], res["msg"]
    assert "yes-please" not in res["msg"]


@pytest.mark.parametrize("parent,alias", [(ROUTED, "ospf_bfd"), (SVI, "ospf_bfd"), (LO, "ospf_passive_interface"),
                                          (ROUTED, "ospf_passive_interface"), (SVI, "ospf_passive_interface")])
def test_an_alias_on_a_parent_that_does_not_register_it_is_diagnosed(tmp_path, parent, alias):
    res = run(tmp_path, parent, {alias: True}, {})
    assert res["failed"] is True
    assert "cannot be validated" in res["msg"] and alias in res["msg"], res["msg"]


def test_an_alias_with_an_unknown_expected_parent_is_diagnosed(tmp_path):
    cfg = r2_cfg(LO, ospf_bfd=True)
    cfg["type"] = "eth"
    cfg["profile"]["mode"] = "not-a-mode"
    res = r2_run(tmp_path, [cfg], r2_back(LO, {"ospfBfdMode": "enable"}))
    assert res["failed"] is True
    assert "ospf_bfd" in res["msg"]


# ------------------------------------------------------------------ nothing else changed
def test_a_profile_without_an_alias_is_unaffected(tmp_path):
    res = run(tmp_path, LO, {"ospf_cost": 11}, {"ospfCost": "11"})
    assert res["failed"] is False, res.get("msg")
    assert run(tmp_path, LO, {"ospf_cost": 11}, {"ospfCost": "12"})["failed"] is True


# ====================================================================================================
# Formerly test_dcnm_interface_validator_full_readback.py
# PR725 review 6132068174: the integration checker on a FULL-TEMPLATE readback, as the controller returns it.
#
# The R2 checker keeps every nvPair (extra="allow"), so a real readback carries the whole template while the expectation names a few
# requested nvPairs. DeepDiff >= 8 then reported the two dicts as one change at 'root' (threshold_to_diff_deeper, default 0.33): a
# correct expectation FAILED, a wrong or missing value failed without naming the field, and the whole readback (sensitive values
# included) was printed as that root difference.
#
# Fixture: fixtures/dcnm_interface_full_readback_trunk.json is CAPTURE_REPLAY of one `dcnm_interface state: query` result read from
# NDFC 12.6.0.267 (one trunk Ethernet, 57 nvPairs), with the serial and the management address replaced by placeholders and nothing
# else changed. Missing-field cases remove the field from a LOCAL COPY (MUTATED_LOCAL_CAPTURE); the controller did not omit it. The
# sensitive value is synthetic. Every case runs the real action plugin (`r2_run`, see test_dcnm_interface_validator.py).
# ====================================================================================================
FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "dcnm_interface_full_readback_trunk.json")
CAPTURE_SWITCH, CAPTURE_SERIAL, CAPTURE_FABRIC = "LEAF101-MGMT", "LEAF101-SERIAL", "FAB1"
CAPTURE_IF = "Ethernet1/12"
LABEL = "ethernet1/12 on " + CAPTURE_SERIAL


def capture():
    with open(FIXTURE) as fh:
        return json.load(fh)


def capture_nvpairs(readback):
    (policy,) = readback["response"]
    (intf,) = policy["interfaces"]
    return intf["nvPairs"]


def run_capture(tmp_path, readback, value):
    """The real ActionModule.run() on the captured readback, expecting ONE registered field on the captured identity."""
    config = [{"name": CAPTURE_IF, "type": "eth", "switch": [CAPTURE_SWITCH], "profile": {"mode": "trunk", "flowcontrol_send": value}}]
    path = tmp_path / "expected.yaml"
    path.write_text(yaml.safe_dump(config))
    action = object.__new__(validator.ActionModule)
    action._task = _Task({"ndfc_data": readback, "config_path": str(path), "check_deleted": False,
                          "test_data": {"fabric": CAPTURE_FABRIC, "sw_sn": {CAPTURE_SWITCH: CAPTURE_SERIAL}}})
    with patch.object(ActionBase, "run", return_value={}):
        return action.run(task_vars={})


def differences(result):
    return result["msg"].split("Differences:", 1)[1] if "Differences:" in result["msg"] else ""


# ------------------------------------------------------------------ the capture really is a full template that triggers the collapse
def test_capture_is_the_full_template_and_default_deepdiff_collapses_it():
    nv = capture_nvpairs(capture())
    assert len(nv) == 57 and nv["flowcontrolSend"] == "off"
    want = {"FABRIC_NAME": CAPTURE_FABRIC, "INTF_NAME": "ethernet1/12", "flowcontrolSend": "off"}
    have = S.DcnmInterfaceQuerySchema.model_validate(capture()).model_dump(exclude_none=True)["response"][0]["interfaces"][0]["nvPairs"]
    # Pins the trigger: without the checker's per-key setting, DeepDiff reports the whole dict at root.
    assert "root" in [str(p) for p in DeepDiff(want, have).get("values_changed", {})]
    assert "values_changed" not in DeepDiff(want, have, threshold_to_diff_deeper=0)


# ------------------------------------------------------------------ correct, wrong value, missing field on the full readback
def test_correct_expectation_on_a_full_readback_passes(tmp_path):
    result = run_capture(tmp_path, capture(), "off")
    assert result["failed"] is False, result["msg"]
    assert "'flowcontrolSend': 'off'" in result["msg"].split("Actual data")[0]   # the requested field was in the comparison


def test_wrong_value_on_a_full_readback_names_the_interface_and_the_field(tmp_path):
    result = run_capture(tmp_path, capture(), "on")
    assert result["failed"] is True
    text = differences(result)
    assert LABEL in text and "'flowcontrolSend': {'expected': 'on', 'actual': 'off'}" in text
    assert "root" not in text and "ADMIN_STATE" not in text


def test_missing_field_on_a_full_readback_is_reported_missing(tmp_path):
    mutated = copy.deepcopy(capture())                      # MUTATED_LOCAL_CAPTURE
    del capture_nvpairs(mutated)["flowcontrolSend"]
    result = run_capture(tmp_path, mutated, "off")
    assert result["failed"] is True
    text = differences(result)
    assert LABEL in text and "'missing': ['flowcontrolSend']" in text and "root" not in text


# ------------------------------------------------------------------ sensitive value inside a wide readback: compared, never printed
def wide(extra):
    """The captured template's nvPairs (identity keys left to r2_back / r2_readback) plus the given ones."""
    nv = dict((k, v) for k, v in capture_nvpairs(capture()).items() if k not in ("FABRIC_NAME", "INTF_NAME", "SERIAL_NUMBER"))
    nv.update(extra)
    return nv


@pytest.mark.parametrize("key, nvpair", [("ospf_auth_key", "OSPF_AUTH_KEY"), ("ospf_authentication_key", "ospfAuthenticationKey")])
def test_sensitive_value_in_a_wide_readback_is_compared_and_never_printed(tmp_path, capsys, key, nvpair):
    cfg = [r2_cfg("int_routed_host", **{key: R2_FAKE_VALUE})]
    ok = r2_run(tmp_path, cfg, r2_back("int_routed_host", wide({nvpair: R2_FAKE_VALUE})))
    bad = r2_run(tmp_path, cfg, r2_back("int_routed_host", wide({nvpair: R2_FAKE_VALUE + "-other"})))
    missing = r2_run(tmp_path, cfg, r2_back("int_routed_host", wide({})))
    out = capsys.readouterr().out
    assert ok["failed"] is False, ok["msg"]
    assert bad["failed"] is True and missing["failed"] is True
    for text in (ok["msg"], bad["msg"], missing["msg"], out):
        assert R2_FAKE_VALUE not in text
    assert nvpair in differences(bad) and S.R2_REDACTED in differences(bad) and "root" not in differences(bad)
    assert "'missing': ['%s']" % nvpair in differences(missing)
