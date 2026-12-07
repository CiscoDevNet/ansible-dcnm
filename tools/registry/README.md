# Interface binding registry: sources and regeneration

`plugins/module_utils/gie_binding_table.py` is a **generated** file ("DO NOT EDIT"). Its canonical source is the set of
registry sources in `tools/registry/slices/` (`registry_slice_*.yaml`), one file per feature family. The generator is
`tools/gie_generate_binding_table.py`. Everything needed to regenerate the table is in this repository.

## What is what

| Path | Role | Used at runtime by the module? |
|------|------|--------------------------------|
| `plugins/module_utils/gie_binding_table.py` | Compiled, versioned table (`BINDING_TABLE`, `PROVENANCE_SHA256`) | Yes. This is the only artifact the module imports. |
| `tools/registry/slices/*.yaml` | Canonical registry sources (one file per family) | No. Development tooling. |
| `tools/gie_generate_binding_table.py` | Deterministic generator and `--check` | No. Development tooling. |
| `tests/unit/modules/dcnm/dcnm_interface/test_binding_registry_sources.py` | Regeneration, determinism, divergence and hygiene tests | Tests only. |

The module never reads YAML or NDFC templates. `tools/` is part of the collection tree (and of the built tarball, as
`tools/gie_generate_binding_table.py` already was), so the source tests run both from a checkout and from the installed
collection that CI tests. No YAML is added to the module runtime path.

## Requirements

Python 3 and PyYAML. PyYAML is already installed with `ansible-core`; no other package or service is needed. Sources are read as
UTF-8, so the result does not depend on the locale.

## Source layout

The sources are grouped by feature family. A file holds every binding of its family, whatever parent template it is declared
on. Within a file, the rows keep the order of the original lots, and each lot's header comment is kept as a section comment.

| File | Family | Rows |
|------|--------|-----:|
| `registry_slice_dhcp_relay.yaml` | DHCP relay servers on the routed Ethernet, routed port-channel and subinterface parents | 3 |
| `registry_slice_eigrp.yaml` | EIGRP on the routed, subinterface, SVI, loopback and routed port-channel parents | 65 |
| `registry_slice_hsrp_ipv6_nd.yaml` | HSRP, IPv6 and neighbor-discovery/redirect fields on the overlay and routed port-channel parents | 24 |
| `registry_slice_interface_common.yaml` | Fields shared by Ethernet, routed, loopback, SVI, port-channel and vPC parents: LLDP, QoS, PFC, ACL, flow control, dampening, ARP, NetFlow and related options | 125 |
| `registry_slice_macsec.yaml` | MACsec on the routed Ethernet and routed port-channel parents | 8 |
| `registry_slice_multicast_bfd.yaml` | PIM and BFD parents | 27 |
| `registry_slice_ospf.yaml` | OSPF parents, including the routed port-channel | 96 |
| `registry_slice_port_channel_vpc.yaml` | Port-channel, vPC, peer-link and uplink parents | 103 |
| `registry_slice_pvlan.yaml` | Private VLAN companion fields | 17 |
| `registry_slice_vlan_mapping.yaml` | VLAN mapping on the Ethernet, port-channel and vPC trunk parents | 6 |

The registry used to be split into 42 files, one per development lot (`registry_slice_0b_22_eigrp.yaml` and so on). Comments in
the sources, in the generator and in the tests still cite those lot names, such as "slice 0b_22". Each lot is now a section of
a family file, introduced by a `# ==== Source lot ... ====` comment, so a lot name can be found with a text search. A lot whose
rows belong to several families keeps its header in the family that holds most of its rows. The other families point to it. Lot
`0b_42_l3po_eigrp` came after the grouping and was added directly as a section of its family file, as were the `a4_*`
and `rp*` lots. Lots `vm1_vlan_mapping` and `dr1_dhcp_relay` came later still and each has a family file of its own. Lot
`smu020_routed_bfd` was added as a section of `registry_slice_multicast_bfd.yaml`, and lot `ps1_pvlan_smu_qos` as a section of
`registry_slice_pvlan.yaml`.

| Original lot | Family files (rows) |
|--------------|---------------------|
| `0b` | `registry_slice_interface_common.yaml` (2), `registry_slice_ospf.yaml` (1) |
| `0b_11` | `registry_slice_interface_common.yaml` (2) |
| `0b_12` | `registry_slice_interface_common.yaml` (2) |
| `0b_13` | `registry_slice_interface_common.yaml` (4) |
| `0b_14` | `registry_slice_port_channel_vpc.yaml` (12) |
| `0b_15` | `registry_slice_port_channel_vpc.yaml` (11) |
| `0b_16` | `registry_slice_interface_common.yaml` (4), `registry_slice_multicast_bfd.yaml` (1) |
| `0b_17` | `registry_slice_interface_common.yaml` (6), `registry_slice_port_channel_vpc.yaml` (10) |
| `0b_18_ospf` | `registry_slice_ospf.yaml` (4) |
| `0b_19_ospf_routed_lot2` | `registry_slice_ospf.yaml` (9) |
| `0b_20_ospf_int_subif` | `registry_slice_ospf.yaml` (14) |
| `0b_20_ospf_int_vlan` | `registry_slice_ospf.yaml` (14) |
| `0b_21_ospf_auth` | `registry_slice_ospf.yaml` (15) |
| `0b_22_eigrp` | `registry_slice_eigrp.yaml` (39) |
| `0b_23_ospf_int_loopback` | `registry_slice_ospf.yaml` (19) |
| `0b_24_bfd` | `registry_slice_multicast_bfd.yaml` (1) |
| `0b_25_eigrp_int_loopback` | `registry_slice_eigrp.yaml` (8) |
| `0b_26_hsrp_int_vlan` | `registry_slice_hsrp_ipv6_nd.yaml` (3) |
| `0b_27_hsrp_ipv6_int_vlan` | `registry_slice_hsrp_ipv6_nd.yaml` (2) |
| `0b_28_redirects_nd` | `registry_slice_hsrp_ipv6_nd.yaml` (9) |
| `0b_3` | `registry_slice_interface_common.yaml` (3) |
| `0b_31_pim` | `registry_slice_multicast_bfd.yaml` (8) |
| `0b_32_ipv6_link_local` | `registry_slice_hsrp_ipv6_nd.yaml` (3) |
| `0b_33_macsec` | `registry_slice_macsec.yaml` (4) |
| `0b_34_tanda2` | `registry_slice_interface_common.yaml` (2), `registry_slice_port_channel_vpc.yaml` (1) |
| `0b_36_vpc_dot1q` | `registry_slice_port_channel_vpc.yaml` (6) |
| `0b_37_smu017_batch1` | `registry_slice_interface_common.yaml` (3), `registry_slice_ospf.yaml` (1), `registry_slice_multicast_bfd.yaml` (1) |
| `0b_38_smu017_loopback_eigrp` | `registry_slice_eigrp.yaml` (5) |
| `0b_39_smu017_l3po_pim_bfd` | `registry_slice_multicast_bfd.yaml` (1) |
| `0b_4` | `registry_slice_multicast_bfd.yaml` (4) |
| `0b_40_smu017_l3po_ospf` | `registry_slice_ospf.yaml` (19) |
| `0b_41_l3po_pim` | `registry_slice_multicast_bfd.yaml` (2) |
| `0b_42_l3po_eigrp` | `registry_slice_eigrp.yaml` (13) |
| `0b_5` | `registry_slice_multicast_bfd.yaml` (4) |
| `0b_6` | `registry_slice_interface_common.yaml` (7) |
| `0b_7` | `registry_slice_interface_common.yaml` (1), `registry_slice_port_channel_vpc.yaml` (1) |
| `0b_8` | `registry_slice_interface_common.yaml` (2) |
| `0b_9` | `registry_slice_interface_common.yaml` (2), `registry_slice_port_channel_vpc.yaml` (3) |
| `a4_1_discovery` | `registry_slice_port_channel_vpc.yaml` (4), `registry_slice_interface_common.yaml` (2) |
| `a4_2_l3po_dampening` | `registry_slice_interface_common.yaml` (7) |
| `a4_3_lacp` | `registry_slice_port_channel_vpc.yaml` (3) |
| `a4_4_stp_protection` | `registry_slice_port_channel_vpc.yaml` (13), `registry_slice_interface_common.yaml` (10) |
| `a4_5_link_settings` | `registry_slice_port_channel_vpc.yaml` (22), `registry_slice_interface_common.yaml` (15) |
| `c1_pvlan_companions` | `registry_slice_pvlan.yaml` (11) |
| `dr1_dhcp_relay` | `registry_slice_dhcp_relay.yaml` (3) |
| `iq1_vpc_pvlan_qos_stats` | `registry_slice_pvlan.yaml` (1) |
| `pl1_peer_link` | `registry_slice_port_channel_vpc.yaml` (4) |
| `ps1_pvlan_smu_qos` | `registry_slice_pvlan.yaml` (5) |
| `rp1_l3po_l3_controls` | `registry_slice_interface_common.yaml` (2), `registry_slice_multicast_bfd.yaml` (1) |
| `rp2_l3po_macsec` | `registry_slice_macsec.yaml` (4) |
| `rp3_l3po_ipv6_redirects` | `registry_slice_hsrp_ipv6_nd.yaml` (7) |
| `rp4_qos_pfc_stats` | `registry_slice_interface_common.yaml` (12) |
| `rp5_netflow` | `registry_slice_interface_common.yaml` (37) |
| `rs1_po_link_transmit_reset_skip` | `registry_slice_port_channel_vpc.yaml` (1) |
| `smu020_routed_bfd` | `registry_slice_multicast_bfd.yaml` (4) |
| `ul1_uplink_access` | `registry_slice_port_channel_vpc.yaml` (12) |
| `vm1_vlan_mapping` | `registry_slice_vlan_mapping.yaml` (6) |

## Commands (run from the repository root, or from anywhere: paths are relative to the script)

```bash
# Verify: regenerate in memory from the sources and compare byte for byte with the versioned table.
# Exit code 0 = identical. Exit code 1 = divergence (first differing lines are printed). Nothing is written.
python3 tools/gie_generate_binding_table.py --check

# Regenerate the versioned table from the sources.
python3 tools/gie_generate_binding_table.py --regenerate

# Both accept --slices DIR and --table FILE to work on a copy.
python3 tools/gie_generate_binding_table.py --check --slices /path/to/copy_of_slices
```

The explicit form `python3 tools/gie_generate_binding_table.py <slice.yaml> [...] <output.py>` is unchanged.

Slices are enumerated by file name, byte-wise, so the order does not depend on the shell or the locale. The compiled rows are
sorted by `(parent_template, parent_nvpair)`, and `PROVENANCE_SHA256` is the SHA-256 of the compiled rows (not of the YAML
bytes). Editing a comment in a slice therefore does not change the table, and any change to a compiled field does.

## Adding or editing a binding

1. Edit (or add) the row in the file of its feature family under `tools/registry/slices/`. A new binding must also be listed in
   `COMMITTED_BINDINGS` in the generator: only committed bindings are compiled, and a row that reuses a committed public
   `profile_key` on another parent is rejected on purpose. Every string row must declare `string_compare`.
2. Run `python3 tools/gie_generate_binding_table.py --regenerate`.
3. Review the diff of **both** the slice and `plugins/module_utils/gie_binding_table.py`. The table diff must contain exactly the
   change you meant (one key per line, so a changed field is one changed line).
4. Run `python3 tools/gie_generate_binding_table.py --check` and the unit tests (`tests/unit/modules/dcnm/dcnm_interface/test_binding_*.py`).
   `test_binding_versions.py` pins the provenance hash on purpose: update it in the same commit, and say why.
5. Commit the slice and the regenerated table together. CI fails if they disagree.

## Compiled metadata and registry-only metadata

The compiled fields are the ones in `FIELDS` in the generator (`reset_wire`, `default_template`, `valid_values`, `mechanism`, ...).
Other keys in a slice (for example `removal_semantics`, and the comments) are **documentation of the contract and its provenance**
and are not compiled. In particular, how an omitted binding is withdrawn under `replaced` / `overridden` is decided by the engine
from the compiled `reset_wire` and `default_template` (`gie_withdrawal_action`), not by `removal_semantics`.

Two compiled fields narrow a row further:

- `patch_versions` lists the exact SMU strings with which the row is admitted among the approved SMUs, for a field that only
  some approved SMU templates declare while all of them report the same NDFC version. A numeric ND release at or above the
  floor still admits the row. Without it, a row follows every approved `patch_version`.
- `disable_unmeasured` makes the module refuse an explicit change from a stored non-default value to the default before any
  request, where the effect of that change on the controller is not measured. No committed row declares it at present.

## Typed lists

A `type: struct_list` row is a template `struct[]` field. It names a `struct_contract` defined in
`plugins/module_utils/interface_struct_lists.py`. The contract validates the playbook list and writes the nvPair as a JSON
object string that wraps the list under the nvPair name (`""` for an empty list). It reads a controller value only in the
form the parent template reads, and compares two values by their rows in any order. Such a row may not declare
`valid_values`, `wire_values`, lengths or numeric bounds: the contract owns the value rules. The generator keeps its own copy
of the contract names (`STRUCT_CONTRACTS`), and a unit test compares the two.

A contract may refuse an explicit empty list over a stored one (`clear_allowed` False). A row of such a contract may declare
`struct_clear_when: {nvpair, value}` to allow that clear on its parent only, while every stored record of the interface holds
`value` in the parent nvPair `nvpair`. The module reads that nvPair from the interface it has already fetched and never sends
it. Declare it only where a full clear was measured on that parent with the nvPair at that value.

## Sanitization policy for the sources

Slices are published. They must not contain absolute or personal paths, references to private evidence files, lab serial numbers,
switch names or management addresses. Measurements are kept as provenance (what was measured, on which NDFC version, the outcome)
but the lab objects are replaced by neutral placeholders (`leaf-A`, `<lab-serial>`, `<lab-ip>`, `<tag>` for routing-process tags).
`test_binding_registry_sources.py` enforces this.
