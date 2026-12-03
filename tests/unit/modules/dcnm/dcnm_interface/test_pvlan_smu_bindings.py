"""SMU-declared PFC, QoS and queuing companions of the port-channel and vPC PVLAN parents (source lot ps1_pvlan_smu_qos)."""

from __future__ import absolute_import, division, print_function

__metaclass__ = type

import copy
import json
import pytest

from ansible_collections.cisco.dcnm.plugins.module_utils import interface_pvlan as P
from ansible_collections.cisco.dcnm.plugins.module_utils.gie_binding_table import BINDING_TABLE
from ansible_collections.cisco.dcnm.plugins.module_utils.gie_binding_table import resolve_binding
from ansible_collections.cisco.dcnm.plugins.module_utils.gie_engine import GIE_ENABLED_PATCH_VERSIONS

from .helpers import binding_harness as h
from .helpers import port_channel_controller as PO
from .helpers import vpc_controller as V
from .helpers.ethernet_controller import IF7
from .helpers.ethernet_controller import run
from .helpers.port_channel_controller import CASES
from .helpers.port_channel_controller import creation_preview
from .helpers.port_channel_controller import new_ctrl
from .helpers.port_channel_controller import item as po_item
from .helpers.vpc_controller import run_vpc
from .helpers.vpc_modes import TP
from .helpers.vpc_modes import baseline_ctrl
from .helpers.vpc_modes import converged_previews
from .helpers.vpc_modes import create_previews
from .helpers.vpc_modes import item as vpc_item
from .helpers.vpc_modes import seeded_ctrl

# ====================================================================================================
# NOT LIVE TESTED. Offline, through the real helpers and the real main() with the existing controller doubles.
#
# The five (parent, nvPair) pairs below are declared by the SMU 017, 018, 020 and 021 templates and not by the stock ND 4.2
# and ND 4.3 templates (read from each template's `parameters` list). Before lot ps1 the PVLAN helpers sent them as native
# companions with no capability gate: the template defaults on every port-channel/vPC PVLAN payload, and any explicit value.
# The contract asserted here:
#   * an explicit value goes through the registry gate: refused before any write unless the binding is applicable
#     (NDFC >= 12.6.0.267 and an approved patch_version, or numeric ND >= 4.4.1 by the engine's existing selector);
#   * the template default is part of the payload only where the binding is applicable or HAVE holds the nvPair;
#   * an omitted value under merged keeps HAVE; under replaced/overridden it resets to the template default only where the
#     binding is applicable, and keeps HAVE otherwise (a missing context never clears);
#   * explicit false/'' is a value like any other.
# "4.4.1" below exercises the engine's numeric selector, which assumes ND >= 4.4.1 ships these templates. It is not
# evidence that a 4.4.1 controller declares them.
# ====================================================================================================
APPROVED = sorted(GIE_ENABLED_PATCH_VERSIONS)[0]
APPLICABLE = [pytest.param(APPROVED, id="approved"), pytest.param("4.4.1", id="nd441-selector")]
NOT_APPLICABLE = [
    pytest.param(None, id="absent"),
    pytest.param("4.3.1.0175006010", id="unapproved"),
    pytest.param("4.3.1.0175006021", id="smu021-not-approved"),
    pytest.param("4.4", id="malformed"),
]
NDFC = "12.6.0.267"

PO_GATED = {"queuing_policy": ("QUEUING_POLICY", "")}
VPC_GATED = {
    "enable_pfc": ("ENABLE_PFC", "false"),
    "enable_qos": ("ENABLE_QOS", "false"),
    "qos_policy": ("QOS_POLICY", ""),
    "queuing_policy": ("QUEUING_POLICY", ""),
}
# A non-default HAVE value and a different explicit value per key.
HAVE_VALUE = {"QUEUING_POLICY": "OLD-QUEUING", "ENABLE_PFC": "true", "ENABLE_QOS": "true", "QOS_POLICY": "OLD-QOS"}
EXPLICIT = {"queuing_policy": ("NEW-QUEUING", "NEW-QUEUING"), "enable_pfc": (True, "true"), "enable_qos": (True, "true"),
            "qos_policy": ("NEW-QOS", "NEW-QOS")}


def _po_raw(**extra):
    raw = {"pvlan_mode": "host", "members": [IF7], "pvlan_association": PO.ASSOC}
    raw.update(extra)
    return raw


def _vpc_raw(**extra):
    raw = {"pvlan_mode": "host", "peer1_members": [V.M1], "peer2_members": [V.M2], "peer1_pcid": 10, "peer2_pcid": 10,
           "pvlan_association": [{"primary_vlan": V.PRIMARY, "secondary_vlan": V.SECONDARY}]}
    raw.update(extra)
    return raw


def _vpc_legs(raw):
    return P.vpc_pair_view(raw, V.PAIR, [V.SN1, V.SN2])


def _po(state, raw, have, patch):
    return P.reconcile_po(state, raw, PO.PO, P.PO_HOST_POLICY if have is not None else None, have, NDFC, patch)


def _vpc(state, raw, have, patch):
    return P.reconcile_vpc(state, raw, "vPC10", _vpc_legs(raw), P.VPC_HOST_POLICY if have is not None else None, have, NDFC, patch)


def _po_have(patch=APPROVED, **nv):
    """HAVE of a port-channel created by this module (with `patch`), plus `nv` as the controller holds it."""
    out = _po("replaced", _po_raw(), None, patch)
    assert not out["blocked"], out["blocked"]
    have = copy.deepcopy(out["nv"])
    have.update(nv)
    return have


def _vpc_have(patch=APPROVED, **nv):
    out = _vpc("replaced", _vpc_raw(), None, patch)
    assert not out["blocked"], out["blocked"]
    have = copy.deepcopy(out["nv"])
    have.update(nv)
    return have


def _stock_have(have, gated):
    """The same HAVE on a stock controller: the template declares none of the gated nvPairs."""
    return dict((k, v) for k, v in have.items() if k not in [nvp for nvp, _d in gated.values()])


KINDS = [
    pytest.param(("po", _po, _po_raw, _po_have, PO_GATED), id="po"),
    pytest.param(("vpc", _vpc, _vpc_raw, _vpc_have, VPC_GATED), id="vpc"),
]


def _cases(gated):
    return sorted(gated)


# ------------------------------------------------------------------ PS1-01 binding identity
def test_ps1_01_the_five_bindings_are_registered_on_the_two_pvlan_parents_only():
    got = dict(((b["parent_template"], b["parent_nvpair"]), b) for b in BINDING_TABLE
               if b["parent_template"] in (P.PO_HOST_POLICY, P.VPC_HOST_POLICY)
               and b["parent_nvpair"] in ("ENABLE_PFC", "ENABLE_QOS", "QOS_POLICY", "QUEUING_POLICY"))
    want = {
        (P.PO_HOST_POLICY, "QUEUING_POLICY"): ("queuing_policy", "string", "", "pc"),
        (P.VPC_HOST_POLICY, "ENABLE_PFC"): ("enable_pfc", "boolean", "false", "vpc"),
        (P.VPC_HOST_POLICY, "ENABLE_QOS"): ("enable_qos", "boolean", "false", "vpc"),
        (P.VPC_HOST_POLICY, "QOS_POLICY"): ("qos_policy", "string", "", "vpc"),
        (P.VPC_HOST_POLICY, "QUEUING_POLICY"): ("queuing_policy", "string", "", "vpc"),
    }
    assert set(got) == set(want)
    for ident, (key, typ, reset, itype) in want.items():
        b = got[ident]
        assert (b["profile_key"], b["type"], b["reset_wire"], b["applicable_interface_type"]) == (key, typ, reset, itype), ident
        assert (b["applicable_mode"], b["mechanism"], b["min_ndfc_version"], b["no_log"]) == ("pvlan", "passthrough", NDFC, False)
        # No per-row patch_versions: the engine's approved set (and its numeric selector) decides, as for the other PVLAN rows.
        assert not b.get("patch_versions"), ident
    # Exactly one owner per nvPair: none of the five is still a native companion of its parent.
    assert not {"queuing_policy"} & set(k for k, _n, _t in P.PO_NATIVE_COMPANIONS)
    assert not set(VPC_GATED) & set(k for k, _n, _t in P.VPC_NATIVE_COMPANIONS)


# ------------------------------------------------------------------ PS1-02 the helper itself
@pytest.mark.parametrize("patch", NOT_APPLICABLE)
def test_ps1_02_inapplicable_declarations_are_dropped_unless_have_holds_them(patch):
    drop = P.drop_inapplicable_declarations
    for policy, gated, builder in ((P.PO_HOST_POLICY, PO_GATED, lambda: P.po_host_nvpairs(_po_raw(), PO.PO)),
                                   (P.VPC_HOST_POLICY, VPC_GATED, lambda: P.vpc_host_nvpairs(_vpc_raw(), "vPC10", _vpc_legs(_vpc_raw())))):
        full = builder()
        nvps = set(nvp for nvp, _d in gated.values())
        assert nvps <= set(full), "the builder still emits the template defaults; the gate removes them"
        out = drop(dict(full), policy, NDFC, patch)
        assert not nvps & set(out) and dict((k, v) for k, v in full.items() if k not in nvps) == out
        # HAVE holds one of them: that one stays (registry_companions keeps HAVE), the others are dropped.
        one = sorted(nvps)[0]
        out = drop(dict(full), policy, NDFC, patch, {one: "x"})
        assert one in out and not (nvps - {one}) & set(out)
    # Another parent is never touched.
    assert P.drop_inapplicable_declarations({"QUEUING_POLICY": ""}, "int_port_channel_trunk_host", NDFC, patch) == {"QUEUING_POLICY": ""}


@pytest.mark.parametrize("patch", APPLICABLE)
def test_ps1_02_applicable_declarations_are_kept(patch):
    full = P.vpc_host_nvpairs(_vpc_raw(), "vPC10", _vpc_legs(_vpc_raw()))
    assert P.drop_inapplicable_declarations(dict(full), P.VPC_HOST_POLICY, NDFC, patch) == full
    full = P.po_host_nvpairs(_po_raw(), PO.PO)
    assert P.drop_inapplicable_declarations(dict(full), P.PO_HOST_POLICY, NDFC, patch) == full


# ------------------------------------------------------------------ PS1-03 creation payload: no default injection
@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("patch", NOT_APPLICABLE)
def test_ps1_03_creation_without_an_applicable_context_does_not_synthesize_the_smu_declarations(kind, patch):
    _name, rec, raw, _have, gated = kind
    out = rec("replaced", raw(), None, patch)
    assert not out["blocked"], out["blocked"]
    assert not set(nvp for nvp, _d in gated.values()) & set(out["nv"])


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("patch", APPLICABLE)
def test_ps1_03_creation_with_an_applicable_context_keeps_the_previous_full_payload(kind, patch):
    name, rec, raw, _have, gated = kind
    out = rec("replaced", raw(), None, patch)
    assert not out["blocked"], out["blocked"]
    builder = P.po_host_nvpairs(raw(), PO.PO) if name == "po" else P.vpc_host_nvpairs(raw(), "vPC10", _vpc_legs(raw()))
    for nvp, default in gated.values():
        assert out["nv"][nvp] == default == builder[nvp], nvp


# ------------------------------------------------------------------ PS1-04 explicit value without the capability: refused
@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("patch", NOT_APPLICABLE)
@pytest.mark.parametrize("state,existing", [("merged", True), ("replaced", True), ("overridden", True), ("replaced", False)])
def test_ps1_04_an_explicit_value_without_an_applicable_context_is_refused_before_any_write(kind, patch, state, existing):
    _name, rec, raw, have_fn, gated = kind
    have = have_fn(**dict((nvp, HAVE_VALUE[nvp]) for nvp, _d in gated.values())) if existing else None
    for key in _cases(gated):
        # Explicit false / '' too: a value is a value, whatever it is.
        for value in (EXPLICIT[key][0], False if isinstance(EXPLICIT[key][0], bool) else ""):
            out = rec(state, raw(**{key: value}), have, patch)
            assert any("requires caller-supplied patch_version" in b and key in b for b in out["blocked"]), (key, value, out["blocked"])


# ------------------------------------------------------------------ PS1-05/06 explicit compatible values and the exact repeat
@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("patch", APPLICABLE)
def test_ps1_05_an_explicit_value_with_an_applicable_context_is_sent_and_its_repeat_is_converged(kind, patch):
    _name, rec, raw, _have, gated = kind
    extra = dict((k, EXPLICIT[k][0]) for k in gated)
    out = rec("replaced", raw(**extra), None, patch)
    assert not out["blocked"], out["blocked"]
    for key, (nvp, _d) in gated.items():
        assert out["nv"][nvp] == EXPLICIT[key][1], key
    have = copy.deepcopy(out["nv"])
    for state in ("merged", "replaced"):
        again = rec(state, raw(**extra), have, patch)
        assert not again["blocked"] and again["update"] is False and again["changed"] == {}, (state, again["changed"])


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("patch", APPLICABLE)
def test_ps1_05_explicit_false_and_empty_clear_a_non_default_have(kind, patch):
    _name, rec, raw, have_fn, gated = kind
    have = have_fn(**dict((nvp, HAVE_VALUE[nvp]) for nvp, _d in gated.values()))
    extra = dict((k, False if isinstance(EXPLICIT[k][0], bool) else "") for k in gated)
    for state in ("merged", "replaced"):
        out = rec(state, raw(**extra), have, patch)
        assert not out["blocked"], out["blocked"]
        for nvp, default in gated.values():
            assert out["nv"][nvp] == default, (state, nvp)
        assert out["update"] is True


# ------------------------------------------------------------------ PS1-07 merged omission keeps HAVE, with or without context
@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("patch", APPLICABLE + NOT_APPLICABLE)
def test_ps1_07_merged_omission_keeps_have(kind, patch):
    _name, rec, raw, have_fn, gated = kind
    have = have_fn(**dict((nvp, HAVE_VALUE[nvp]) for nvp, _d in gated.values()))
    out = rec("merged", raw(), have, patch)
    assert not out["blocked"], out["blocked"]
    for nvp, _d in gated.values():
        assert out["nv"][nvp] == HAVE_VALUE[nvp], nvp
    assert out["update"] is False


# ------------------------------------------------------------------ PS1-08/09 replaced/overridden omission without context
@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("patch", NOT_APPLICABLE)
@pytest.mark.parametrize("state", ["replaced", "overridden"])
def test_ps1_08_replaced_omission_without_context_never_clears_have(kind, patch, state):
    _name, rec, raw, have_fn, gated = kind
    have = have_fn(**dict((nvp, HAVE_VALUE[nvp]) for nvp, _d in gated.values()))
    out = rec(state, raw(), have, patch)
    assert not out["blocked"], out["blocked"]
    for nvp, _d in gated.values():
        assert out["nv"][nvp] == HAVE_VALUE[nvp], nvp
    assert out["update"] is False


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("patch", NOT_APPLICABLE)
@pytest.mark.parametrize("state", ["merged", "replaced", "overridden"])
def test_ps1_09_a_stock_have_without_the_declarations_gets_none_injected(kind, patch, state):
    _name, rec, raw, have_fn, gated = kind
    have = _stock_have(have_fn(patch=None), gated)
    out = rec(state, raw(), have, patch)
    assert not out["blocked"], out["blocked"]
    assert not set(nvp for nvp, _d in gated.values()) & set(out["nv"])
    assert out["update"] is False, out["changed"]


# ------------------------------------------------------------------ PS1-10 compatible replaced/overridden omission resets
@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("patch", APPLICABLE)
@pytest.mark.parametrize("state", ["replaced", "overridden"])
def test_ps1_10_compatible_replaced_omission_resets_to_the_template_default(kind, patch, state):
    _name, rec, raw, have_fn, gated = kind
    have = have_fn(**dict((nvp, HAVE_VALUE[nvp]) for nvp, _d in gated.values()))
    out = rec(state, raw(), have, patch)
    assert not out["blocked"], out["blocked"]
    for nvp, default in gated.values():
        assert out["nv"][nvp] == default, nvp
    assert out["update"] is True


# ------------------------------------------------------------------ PS1-11 raw validation keeps the name form and the type
def test_ps1_11_raw_validation_keeps_the_policy_name_form_and_the_type_check():
    assert P.po_not_implemented(_po_raw(queuing_policy="two words")) == [
        "queuing_policy must be one policy-map name without whitespace, or '' to remove it"]
    assert P.po_not_implemented(_po_raw(queuing_policy="")) == []
    reasons = P.vpc_not_implemented(_vpc_raw(qos_policy="a b", queuing_policy="c d"), "vPC10")
    assert any(r.startswith("qos_policy must be one policy-map name") for r in reasons)
    assert any(r.startswith("queuing_policy must be one policy-map name") for r in reasons)
    reasons = P.vpc_not_implemented(_vpc_raw(enable_pfc="yes"), "vPC10")
    assert reasons and "enable_pfc" in reasons[0] and "invalid native type" in reasons[0]
    # The port-channel PVLAN parent still has no ingress QoS and no PFC public key.
    assert P.po_not_implemented(_po_raw(enable_qos=True)) and P.po_not_implemented(_po_raw(enable_pfc=True))


def test_ps1_11_the_qos_cross_field_rule_still_holds_on_the_resulting_state():
    out = _vpc("replaced", _vpc_raw(qos_policy="X"), None, APPROVED)
    assert any("qos_policy requires enable_qos true" in b for b in out["blocked"]), out["blocked"]
    out = _vpc("replaced", _vpc_raw(enable_qos=True), None, APPROVED)
    assert any("enable_qos true needs a qos_policy" in b for b in out["blocked"]), out["blocked"]


# ------------------------------------------------------------------ PS1-20.. the real main()
def _po_writes(c):
    return [(m, p, json.loads(b) if isinstance(b, str) else b) for m, p, b in c.calls if m in ("POST", "PUT", "DELETE")]


def _nvpair_keys(writes):
    keys = set()

    def walk(obj):
        if isinstance(obj, dict):
            if isinstance(obj.get("nvPairs"), dict):
                keys.update(obj["nvPairs"])
            for v in obj.values():
                walk(v)
        elif isinstance(obj, list):
            for x in obj:
                walk(x)
    for _m, _p, b in writes:
        walk(b)
    return keys


def test_ps1_20_po_creation_through_main_sends_queuing_policy_only_with_an_applicable_patch():
    mode = "promiscuous"
    profile, _lines = CASES[mode]
    sent = {}
    for patch in (None, APPROVED):
        c = new_ctrl(mode)
        c.previews = [creation_preview(mode, CASES[mode][1])]
        status, result = run(c, [po_item(mode, **profile)], state="replaced", patch_version=patch)
        assert status == "exit" and result["changed"] is True, result.get("msg")
        sent[patch] = _nvpair_keys(_po_writes(c))
    assert "QUEUING_POLICY" not in sent[None] and "QUEUING_POLICY" in sent[APPROVED]


@pytest.mark.parametrize("patch", NOT_APPLICABLE)
def test_ps1_21_po_creation_through_main_with_an_explicit_queuing_policy_and_no_capability_writes_nothing(patch):
    mode = "promiscuous"
    profile, _lines = CASES[mode]
    c = new_ctrl(mode)
    status, result = run(c, [po_item(mode, queuing_policy="Q-OUT", **profile)], state="replaced", patch_version=patch)
    assert status == "fail" and "queuing_policy" in result["msg"] and "patch_version" in result["msg"], result.get("msg")
    assert _po_writes(c) == []


@pytest.mark.parametrize("key,value", [("enable_pfc", True), ("enable_pfc", False), ("queuing_policy", "Q-OUT"), ("queuing_policy", "")])
@pytest.mark.parametrize("state", ["merged", "replaced", "overridden"])
def test_ps1_22_vpc_update_through_main_with_an_explicit_value_and_no_capability_writes_nothing(key, value, state):
    ctrl = seeded_ctrl(TP)
    converged_previews(ctrl, TP)
    status, result = run_vpc(ctrl, [vpc_item(TP, **{key: value})], state=state)
    assert status == "fail" and key in result["msg"] and "patch_version" in result["msg"], result.get("msg")
    assert ctrl.writes() == []


def test_ps1_23_vpc_creation_through_main_sends_the_four_declarations_only_with_an_applicable_patch():
    gated = set(nvp for nvp, _d in VPC_GATED.values())
    sent = {}
    for patch in (None, "4.3.1.0175006010", APPROVED, "4.4.1"):
        c = baseline_ctrl(TP)
        create_previews(c, TP)
        status, result = run_vpc(c, [vpc_item(TP)], patch_version=patch)
        assert status == "exit" and result["changed"] is True, result.get("msg")
        sent[patch] = _nvpair_keys([(m, p, json.loads(b) if isinstance(b, str) else b) for m, p, b in c.calls
                                    if m in ("POST", "PUT")])
    assert not gated & sent[None] and not gated & sent["4.3.1.0175006010"]
    assert gated <= sent[APPROVED] and gated <= sent["4.4.1"]


def test_ps1_24_vpc_query_and_converged_merged_without_context_write_nothing():
    ctrl = seeded_ctrl(TP)
    converged_previews(ctrl, TP)
    status, result = run_vpc(ctrl, [{"name": "vpc10", "switch": [V.IP1, V.IP2]}], state="query")
    assert status == "exit" and ctrl.writes() == [], result.get("msg")
    ctrl = seeded_ctrl(TP)
    converged_previews(ctrl, TP)
    status, result = run_vpc(ctrl, [vpc_item(TP)], state="merged")
    assert status == "exit" and ctrl.writes() == [], result.get("msg")


# ------------------------------------------------------------------ PS1-30 conventional controls are untouched
@pytest.mark.parametrize("patch", [None, APPROVED])
def test_ps1_30_conventional_port_channel_queuing_and_pfc_do_not_need_a_patch(patch):
    res, calls = h.run(h.base_for(h.PC_TRUNK, queuing_policy="CONV-Q", enable_pfc=True), "merged", parent=h.PC_TRUNK, patch_version=patch)
    assert not res.get("failed"), res.get("msg")
    nv = [n for n in h.request_nvpairs(calls) if "QUEUING_POLICY" in n]
    assert nv and all(n["QUEUING_POLICY"] == "CONV-Q" and str(n["ENABLE_PFC"]).lower() == "true" for n in nv), nv


def test_ps1_30_no_conventional_row_of_these_nvpairs_was_added_or_changed():
    conventional = [b for b in BINDING_TABLE if b["parent_nvpair"] in ("ENABLE_PFC", "ENABLE_QOS", "QOS_POLICY", "QUEUING_POLICY")
                    and "pvlan" not in b["parent_template"]]
    # The conventional rows of these nvPairs are owned by other lots (pinned in test_binding_qos_pfc_resets.py); lot ps1 adds
    # rows on the two PVLAN parents only.
    assert all(b["parent_template"] not in (P.PO_HOST_POLICY, P.VPC_HOST_POLICY) for b in conventional)
    assert resolve_binding("int_port_channel_trunk_host", "queuing_policy") is None
