"""Deterministic generator for the interface binding table.

Compiles the approved bindings from the registry YAML into a static Python artifact under
plugins/module_utils/. Runtime imports that artifact only; it never reads YAML or NDFC
template files.

Only the bindings listed in COMMITTED_BINDINGS are compiled. A registry row outside that set
is skipped -- except when it reuses a committed public profile_key on a different parent,
which is rejected: the same public name exists under other mechanisms (for example
int_vpc_trunk_host::GUARD_MODE is child_pti), and skipping it silently would make a
non-passthrough binding look merely unselected.

The curated `profile_key` in the registry is authoritative. It is never derived by
lower-casing an nvPair name; a row whose profile_key does not match the committed value is
rejected rather than rewritten.

Usage (explicit):  python3 gie_generate_binding_table.py <registry_yaml> [<more_yaml> ...] <output_py>
Usage (in repo):    python3 tools/gie_generate_binding_table.py --check        # regenerate in memory from tools/registry/slices,
                                                                          # fail if it differs from the versioned table
                    python3 tools/gie_generate_binding_table.py --regenerate   # rewrite plugins/module_utils/gie_binding_table.py
                    (both accept --slices DIR and --table FILE; see tools/registry/README.md)
Deterministic: same input -> byte-identical output (sorted keys, fixed formatting, provenance
sha256 over the compiled rows).
"""
import difflib
import glob
import hashlib
import json
import os
import sys

try:
    import yaml
except ImportError:  # pragma: no cover - environment, not logic
    raise SystemExit("PyYAML is required to read the registry slices (it is installed with ansible-core; otherwise: pip install PyYAML)")

COMMITTED_BINDINGS = {
    # WITHDRAWN: the three fabric-loopback OSPF-auth bindings.
    #
    # OSPF authentication on a fabric loopback is UNDERLAY authentication and the fabric owns
    # it. The template gates the whole block on `linkStateRouting == "ospf"` and reads
    # OSPF_AUTH_ENABLE, OSPF_AUTH_KEY_ID and OSPF_AUTH_KEY from fabricSettings, treating any
    # interface value as a mere override -- which a keychain fabric setting then deletes.
    # Configuring it per loopback is not part of the product.
    #
    # They were the only child_pti bindings in this table, and the two global validators that
    # served them (dcnm_intf_validate_ospf_auth_key_input and ..._message_digest_input) rejected
    # ospf_auth_key on ANY interface whose type was not "lo" -- which blocked registering
    # legitimate OSPF auth on int_routed_host, int_subif and int_vlan, where it is a
    # self-contained interface feature with no fabric involvement.
    #
    # Withdrawing them is not the same as deleting configuration: see
    # test_gie_loopback_auth_is_fabric_owned.py, which pins that an unrelated loopback update
    # still preserves everything the fabric manages.

    # Host ethernet and port-channel parents, passthrough.
    ("int_access_host", "flowcontrolReceive"): "flowcontrol_receive",
    ("int_trunk_host", "flowcontrolReceive"): "flowcontrol_receive",
    ("int_access_host", "flowcontrolSend"): "flowcontrol_send",
    ("int_trunk_host", "flowcontrolSend"): "flowcontrol_send",

    ("int_trunk_host", "GUARD_MODE"): "guard_mode",
    ("int_port_channel_trunk_host", "GUARD_MODE"): "guard_mode",


    ("int_access_host", "aclFilter"): "acl_filter",
    ("int_trunk_host", "aclFilter"): "acl_filter",
    ("int_port_channel_access_host", "aclFilter"): "acl_filter",
    ("int_port_channel_trunk_host", "aclFilter"): "acl_filter",
    ("int_port_channel_dot1q_tunnel_host", "aclFilter"): "acl_filter",

    ("int_access_host", "spanningTreePortType"): "spanning_tree_port_type",
    ("int_trunk_host", "spanningTreePortType"): "spanning_tree_port_type",

    ("int_access_host", "qosStatsSuppressed"): "disable_qos_stats",
    ("int_trunk_host", "qosStatsSuppressed"): "disable_qos_stats",
    ("int_access_host", "queuingStats"): "disable_queuing_stats",
    ("int_trunk_host", "queuingStats"): "disable_queuing_stats",

    # The same four fields on the port-channel host parents. DISABLE_LLDP differs from the
    # other three: the parent delegates it to the member policy instead of emitting the CLI
    # itself, so whether it takes effect is measured rather than assumed. See the registry source. Each was originally registered
    # only on the parents under test at the time; sweeping all 98 templates showed the
    # port-channel parents declare them too. An unregistered binding does not fail -- the
    # module answers "not supported on this interface", which is false: the template declares
    # it, the registry did not.
    ("int_port_channel_access_host", "spanningTreePortType"): "spanning_tree_port_type",
    ("int_port_channel_trunk_host", "spanningTreePortType"): "spanning_tree_port_type",
    ("int_port_channel_dot1q_tunnel_host", "spanningTreePortType"): "spanning_tree_port_type",


    ("int_port_channel_access_host", "qosStatsSuppressed"): "disable_qos_stats",
    ("int_port_channel_trunk_host", "qosStatsSuppressed"): "disable_qos_stats",
    ("int_port_channel_dot1q_tunnel_host", "qosStatsSuppressed"): "disable_qos_stats",

    ("int_port_channel_access_host", "queuingStats"): "disable_queuing_stats",
    ("int_port_channel_trunk_host", "queuingStats"): "disable_queuing_stats",
    ("int_port_channel_dot1q_tunnel_host", "queuingStats"): "disable_queuing_stats",

    # The two vPC host parents, passthrough. These are the only vPC parents a playbook can
    # reach: the module builds its policy key as <type>_<mode> and pol_types carries just
    # "vpc_trunk" and "vpc_access". The intermediate _po_11_1 and the _po_member_11_1 levels
    # are created by the host template itself and are not registered.
    #
    # The docstring above names int_vpc_trunk_host::GUARD_MODE as child_pti. That referred to
    # the TEMPLATE delegating the value to a child, which it does -- but `mechanism` here means
    # who owns validation, the invalid-parent guard, the generic prof_spec, carry-forward and
    # wire-form conversion. vPC has no dedicated machinery for any of those, and
    # int_port_channel_trunk_host::DISABLE_LLDP already sets the precedent: it delegates to a
    # member template and is registered passthrough. Delegation does not decide the mechanism.
    #
    # Measured, not inferred: writing GUARD_MODE=root into the vpc55 parent's nvPairs produced
    # `spanning-tree guard root` on both peers. See the source lot 0b_15 in registry_slice_port_channel_vpc.yaml.
    ("int_vpc_trunk_host", "spanningTreePortType"): "spanning_tree_port_type",
    ("int_vpc_access_host", "spanningTreePortType"): "spanning_tree_port_type",


    ("int_vpc_trunk_host", "aclFilter"): "acl_filter",
    ("int_vpc_access_host", "aclFilter"): "acl_filter",

    # trunk only: int_vpc_access_host does not declare GUARD_MODE.
    ("int_vpc_trunk_host", "GUARD_MODE"): "guard_mode",

    ("int_vpc_trunk_host", "qosStatsSuppressed"): "disable_qos_stats",
    ("int_vpc_access_host", "qosStatsSuppressed"): "disable_qos_stats",

    ("int_vpc_trunk_host", "queuingStats"): "disable_queuing_stats",
    ("int_vpc_access_host", "queuingStats"): "disable_queuing_stats",

    # int_vpc_dot1q_tunnel -- the vPC dot1q-tunnel parent. The same six public keys as
    # int_vpc_access_host and int_port_channel_dot1q_tunnel_host, read from the INSTALLED
    # parent declarations and its forwarding: four reach each peer's
    # int_vpc_dot1q_tunnel_po_11_1, the two LLDP fields each member's
    # int_vpc_dot1q_tunnel_po_member_11_1. Each carries the reset of its explicit neutral,
    # measured on this parent on both peers. See the source lot 0b_36 in registry_slice_port_channel_vpc.yaml.
    ("int_vpc_dot1q_tunnel", "aclFilter"): "acl_filter",
    ("int_vpc_dot1q_tunnel", "spanningTreePortType"): "spanning_tree_port_type",
    ("int_vpc_dot1q_tunnel", "qosStatsSuppressed"): "disable_qos_stats",
    ("int_vpc_dot1q_tunnel", "queuingStats"): "disable_queuing_stats",
    ("int_vpc_dot1q_tunnel", "lldpTransmit"): "disable_lldp_transmit",
    ("int_vpc_dot1q_tunnel", "lldpReceive"): "disable_lldp_receive",

    # The three PVLAN parents: the same public keys, types and
    # reset forms as the sibling host parents above, read from the INSTALLED PVLAN templates. The
    # PVLAN helper keeps the PVLAN core and the CLI model of the child/member these values reach;
    # the registry owns their explicit value (patch_version gate) and their withdrawal. The resets
    # are inferred from the siblings, NOT measured on a PVLAN parent. See
    # the source lot c1 in registry_slice_pvlan.yaml.
    ("int_pvlan_host", "lldpTransmit"): "disable_lldp_transmit",
    ("int_pvlan_host", "lldpReceive"): "disable_lldp_receive",
    ("int_port_channel_pvlan_host", "lldpTransmit"): "disable_lldp_transmit",
    ("int_port_channel_pvlan_host", "lldpReceive"): "disable_lldp_receive",
    ("int_port_channel_pvlan_host", "spanningTreePortType"): "spanning_tree_port_type",
    ("int_port_channel_pvlan_host", "queuingStats"): "disable_queuing_stats",
    ("int_vpc_pvlan_host", "lldpTransmit"): "disable_lldp_transmit",
    ("int_vpc_pvlan_host", "lldpReceive"): "disable_lldp_receive",
    ("int_vpc_pvlan_host", "spanningTreePortType"): "spanning_tree_port_type",
    ("int_vpc_pvlan_host", "queuingStats"): "disable_queuing_stats",
    ("int_vpc_pvlan_host", "aclFilter"): "acl_filter",
    # PR725 ingress QoS: qosStatsSuppressed of the vPC PVLAN parent, the sibling vPC parents' public key and reset form
    # (inferred, NOT measured on a PVLAN parent). See the source lot iq1 in registry_slice_pvlan.yaml.
    ("int_vpc_pvlan_host", "qosStatsSuppressed"): "disable_qos_stats",
    # PFC, QoS and queuing of the port-channel and vPC PVLAN parents: declared by the SMU templates, not by the stock ND
    # templates, so the patch_version gate decides them per (parent, field). See the source lot ps1 in registry_slice_pvlan.yaml.
    ("int_port_channel_pvlan_host", "QUEUING_POLICY"): "queuing_policy",
    ("int_vpc_pvlan_host", "ENABLE_PFC"): "enable_pfc",
    ("int_vpc_pvlan_host", "ENABLE_QOS"): "enable_qos",
    ("int_vpc_pvlan_host", "QOS_POLICY"): "qos_policy",
    ("int_vpc_pvlan_host", "QUEUING_POLICY"): "queuing_policy",

    # int_routed_host -- the first non-switchport parent after the fabric loopback.
    #
    # Four of these six delegate to a child template (interface_lldp_disable,
    # bfd_no_echo_interface, interface_ip_arp_timeout_11_1,
    # interface_ip_access_group_in_11_1), all verified present on 12.6.0.267. Per the
    # precedent recorded above for int_port_channel_trunk_host::DISABLE_LLDP, delegation does
    # not decide the mechanism: the module writes one parent nvPair, so these stay passthrough.
    ("int_routed_host", "bfdEcho"): "disable_bfd_echo",

    # IsShow="ENABLE_QOS==true" / QUEUING_POLICY!='' -- these only append `no-stats` to the
    # service-policy line the QoS scaffold emits. Unlike the dot1q port-channel, the scaffold
    # is native to eth_prof_spec_routed_host, so they are reachable from the data model.
    ("int_routed_host", "qosStatsSuppressed"): "disable_qos_stats",
    ("int_routed_host", "queuingStats"): "disable_queuing_stats",

    # ARP_TIMEOUT is deliberately NOT committed yet. int_subif and int_vlan declare it too and
    # both are reachable (pol_types "sub_int_subint" and "svi_vlan"), so committing it on the
    # routed parent alone would make the module answer "not supported on this interface" for
    # the other two -- which is false, and is exactly the failure this table exists to prevent.
    # It goes in as one lot across the three parents, with its own prof_spec work and its own
    # live run. The generator enforces this: it rejects a row that claims a committed public
    # profile_key from an uncommitted parent rather than skipping it silently.
    ("int_routed_host", "ipv4AclIn"): "ipv4_acl_in",
    # DISABLE_LLDP was retired: the newer release removes it from all eight parents
    # and splits it into two independent fields. This is not a rename: the old field disabled
    # both directions together; these can disable either direction. See the source lot 0b_17 in registry_slice_port_channel_vpc.yaml.
    #
    # Keeping the old binding would be worse than removing it: a PTI accepts nvPairs its
    # template does not declare. DISABLE_LLDP would still travel through the API and appear
    # valid, but would never produce CLI.
    ("int_access_host", "lldpTransmit"): "disable_lldp_transmit",
    ("int_trunk_host", "lldpTransmit"): "disable_lldp_transmit",
    ("int_routed_host", "lldpTransmit"): "disable_lldp_transmit",
    ("int_port_channel_access_host", "lldpTransmit"): "disable_lldp_transmit",
    ("int_port_channel_trunk_host", "lldpTransmit"): "disable_lldp_transmit",
    ("int_port_channel_dot1q_tunnel_host", "lldpTransmit"): "disable_lldp_transmit",
    ("int_vpc_access_host", "lldpTransmit"): "disable_lldp_transmit",
    ("int_vpc_trunk_host", "lldpTransmit"): "disable_lldp_transmit",

    ("int_access_host", "lldpReceive"): "disable_lldp_receive",
    ("int_trunk_host", "lldpReceive"): "disable_lldp_receive",
    ("int_routed_host", "lldpReceive"): "disable_lldp_receive",
    ("int_port_channel_access_host", "lldpReceive"): "disable_lldp_receive",
    ("int_port_channel_trunk_host", "lldpReceive"): "disable_lldp_receive",
    ("int_port_channel_dot1q_tunnel_host", "lldpReceive"): "disable_lldp_receive",
    ("int_vpc_access_host", "lldpReceive"): "disable_lldp_receive",
    ("int_vpc_trunk_host", "lldpReceive"): "disable_lldp_receive",

    # OSPF on the routed host parent, child_pti. FOUR ONLY, on purpose: this is the first
    # time child_pti is exercised on a routed parent rather than the fabric loopback, and
    # every OSPF field is gated IsShow="ENABLE_OSPF==true" so none can be tested alone.
    # The gate plus the two the template marks IsMandatory feed one shared base child;
    # OSPF_COST is the value field under test, with unambiguous CLI and no secret.
    # The remaining OSPF fields stay out until this slice is measured on hardware.
    ("int_routed_host", "ospf"): "enable_ospf",
    ("int_routed_host", "ospfTag"): "ospf_tag",
    ("int_routed_host", "ospfAuthentication"): "enable_ospf_auth",
    ("int_routed_host", "OSPF_AUTH_KEY_ID"): "ospf_auth_key_id",
    ("int_routed_host", "OSPF_AUTH_KEY"): "ospf_auth_key",
    ("int_routed_host", "ospfAuthenticationKeyType"): "ospf_authentication_key_type",
    ("int_routed_host", "ospfAuthenticationKey"): "ospf_authentication_key",
    ("int_routed_host", "OSPF_AREA_ID"): "ospf_area_id",
    ("int_routed_host", "ospfCost"): "ospf_cost",

    # Lot 2: the nine non-authentication OSPF fields on the same parent. All gated by
    # ENABLE_OSPF, all IsMandatory=false, each with its own child template -- so they are
    # independent value fields behind one gate, not a composite.
    #
    # The three enums default to "no_change", NDFC's sentinel for "leave the device alone".
    # That is the controller's semantics; the engine validates enum membership and transports
    # the string, exactly as it already does for GUARD_MODE ("no") and SPANNING_TREE_PORT_TYPE.
    #
    # The five authentication fields are deliberately NOT here: they carry or gate secrets, and
    # three already exist as child_pti on int_fabric_loopback_11_1. Registering the same nvPair
    # on a second parent is a per-(parent, nvpair) mechanism decision, not a copy.
    ("int_routed_host", "ospfMtuIgnore"): "ospf_mtu_ignore",
    ("int_routed_host", "ospfShutdown"): "ospf_shutdown",
    ("int_routed_host", "ospfHelloInterval"): "ospf_hello_interval",
    ("int_routed_host", "ospfDeadInterval"): "ospf_dead_interval",
    ("int_routed_host", "ospfTransmitDelay"): "ospf_transmit_delay",
    ("int_routed_host", "ospfPriority"): "ospf_priority",
    ("int_routed_host", "ospfPassiveMode"): "ospf_passive_mode",
    ("int_routed_host", "ospfNetworkType"): "ospf_network_type",
    ("int_routed_host", "ospfBfdMode"): "ospf_bfd_mode",

    # int_subif and int_vlan -- the first bindings ever registered for these two parents. Both
    # needed the engine hooked into their validator and builder first; neither had it.
    #
    # Extracted per parent, never copied: the three OSPF parents model the same concepts with
    # different nvPairs and even different TYPES.
    #
    #     concept      int_routed_host       int_subif                 int_vlan
    #     passive      OSPF_PASSIVE_MODE     OSPF_PASSIVE_INTERFACE    OSPF_PASSIVE_MODE
    #                  enum                  boolean                   enum
    #     bfd          OSPF_BFD_MODE         OSPF_BFD                  OSPF_BFD_MODE
    #                  enum                  boolean                   enum
    #     retransmit   absent                OSPF_RETRANSMIT_INTERVAL  OSPF_RETRANSMIT_INTERVAL
    #
    # This is why the table is keyed by (parent_template, parent_nvpair). A slice copied from
    # the routed parent would have registered nvPairs that do not exist on the other two.
    ("int_subif", "ospf"): "enable_ospf",
    ("int_subif", "OSPF_AREA_ID"): "ospf_area_id",
    ("int_subif", "ospfBfdMode"): "ospf_bfd_mode",
    ("int_subif", "ospfCost"): "ospf_cost",
    ("int_subif", "ospfDeadInterval"): "ospf_dead_interval",
    ("int_subif", "ospfHelloInterval"): "ospf_hello_interval",
    ("int_subif", "ospfMtuIgnore"): "ospf_mtu_ignore",
    ("int_subif", "ospfNetworkType"): "ospf_network_type",
    ("int_subif", "ospfPassiveMode"): "ospf_passive_mode",
    ("int_subif", "ospfPriority"): "ospf_priority",
    ("int_subif", "ospfRetransmitInterval"): "ospf_retransmit_interval",
    ("int_subif", "ospfShutdown"): "ospf_shutdown",
    ("int_subif", "ospfTag"): "ospf_tag",
    ("int_subif", "ospfAuthentication"): "enable_ospf_auth",
    ("int_subif", "OSPF_AUTH_KEY_ID"): "ospf_auth_key_id",
    ("int_subif", "OSPF_AUTH_KEY"): "ospf_auth_key",
    ("int_subif", "ospfAuthenticationKeyType"): "ospf_authentication_key_type",
    ("int_subif", "ospfAuthenticationKey"): "ospf_authentication_key",
    ("int_subif", "ospfTransmitDelay"): "ospf_transmit_delay",
    ("int_vlan", "ospf"): "enable_ospf",
    ("int_vlan", "OSPF_AREA_ID"): "ospf_area_id",
    ("int_vlan", "ospfBfdMode"): "ospf_bfd_mode",
    ("int_vlan", "ospfCost"): "ospf_cost",
    ("int_vlan", "ospfDeadInterval"): "ospf_dead_interval",
    ("int_vlan", "ospfHelloInterval"): "ospf_hello_interval",
    ("int_vlan", "ospfMtuIgnore"): "ospf_mtu_ignore",
    ("int_vlan", "ospfNetworkType"): "ospf_network_type",
    ("int_vlan", "ospfPassiveMode"): "ospf_passive_mode",
    ("int_vlan", "ospfPriority"): "ospf_priority",
    ("int_vlan", "ospfRetransmitInterval"): "ospf_retransmit_interval",
    ("int_vlan", "ospfShutdown"): "ospf_shutdown",
    ("int_vlan", "ospfTag"): "ospf_tag",
    ("int_vlan", "ospfAuthentication"): "enable_ospf_auth",
    ("int_vlan", "OSPF_AUTH_KEY_ID"): "ospf_auth_key_id",
    ("int_vlan", "OSPF_AUTH_KEY"): "ospf_auth_key",
    ("int_vlan", "ospfAuthenticationKeyType"): "ospf_authentication_key_type",
    ("int_vlan", "ospfAuthenticationKey"): "ospf_authentication_key",
    ("int_vlan", "ospfTransmitDelay"): "ospf_transmit_delay",

    # --- EIGRP on int_routed_host (slice 0b_22) ---
    ("int_routed_host", "eigrpProcessTag"): "eigrp_process_tag",
    ("int_routed_host", "eigrpRouting"): "enable_eigrp_routing",
    ("int_routed_host", "eigrpIpv6Routing"): "enable_eigrp_ipv6_routing",
    ("int_routed_host", "eigrpIpv4Passive"): "eigrp_ipv4_passive",
    ("int_routed_host", "eigrpNoIpv4Passive"): "eigrp_no_ipv4_passive",
    ("int_routed_host", "eigrpNoIpv6Passive"): "eigrp_no_ipv6_passive",
    ("int_routed_host", "eigrpShutdown"): "enable_eigrp_shutdown",
    ("int_routed_host", "eigrpBfd"): "enable_eigrp_bfd",
    ("int_routed_host", "eigrpBfdDisable"): "disable_eigrp_bfd",
    ("int_routed_host", "eigrpIpv4DistributeListPrefixList"): "eigrp_ipv4_distribute_list_prefix_list",
    ("int_routed_host", "eigrpIpv4DistributeListDirection"): "eigrp_ipv4_distribute_list_direction",
    ("int_routed_host", "eigrpIpv6DistributeListPrefixList"): "eigrp_ipv6_distribute_list_prefix_list",
    ("int_routed_host", "eigrpIpv6DistributeListDirection"): "eigrp_ipv6_distribute_list_direction",
    # --- EIGRP on int_subif (slice 0b_22) ---
    ("int_subif", "eigrpProcessTag"): "eigrp_process_tag",
    ("int_subif", "eigrpRouting"): "enable_eigrp_routing",
    ("int_subif", "eigrpIpv6Routing"): "enable_eigrp_ipv6_routing",
    ("int_subif", "eigrpIpv4Passive"): "eigrp_ipv4_passive",
    ("int_subif", "eigrpNoIpv4Passive"): "eigrp_no_ipv4_passive",
    ("int_subif", "eigrpNoIpv6Passive"): "eigrp_no_ipv6_passive",
    ("int_subif", "eigrpShutdown"): "enable_eigrp_shutdown",
    ("int_subif", "eigrpBfd"): "enable_eigrp_bfd",
    ("int_subif", "eigrpBfdDisable"): "disable_eigrp_bfd",
    ("int_subif", "eigrpIpv4DistributeListPrefixList"): "eigrp_ipv4_distribute_list_prefix_list",
    ("int_subif", "eigrpIpv4DistributeListDirection"): "eigrp_ipv4_distribute_list_direction",
    ("int_subif", "eigrpIpv6DistributeListPrefixList"): "eigrp_ipv6_distribute_list_prefix_list",
    ("int_subif", "eigrpIpv6DistributeListDirection"): "eigrp_ipv6_distribute_list_direction",
    # --- EIGRP on int_vlan (slice 0b_22) ---
    ("int_vlan", "eigrpProcessTag"): "eigrp_process_tag",
    ("int_vlan", "eigrpRouting"): "enable_eigrp_routing",
    ("int_vlan", "eigrpIpv6Routing"): "enable_eigrp_ipv6_routing",
    ("int_vlan", "eigrpIpv4Passive"): "eigrp_ipv4_passive",
    ("int_vlan", "eigrpNoIpv4Passive"): "eigrp_no_ipv4_passive",
    ("int_vlan", "eigrpNoIpv6Passive"): "eigrp_no_ipv6_passive",
    ("int_vlan", "eigrpShutdown"): "enable_eigrp_shutdown",
    ("int_vlan", "eigrpBfd"): "enable_eigrp_bfd",
    ("int_vlan", "eigrpBfdDisable"): "disable_eigrp_bfd",
    ("int_vlan", "eigrpIpv4DistributeListPrefixList"): "eigrp_ipv4_distribute_list_prefix_list",
    ("int_vlan", "eigrpIpv4DistributeListDirection"): "eigrp_ipv4_distribute_list_direction",
    ("int_vlan", "eigrpIpv6DistributeListPrefixList"): "eigrp_ipv6_distribute_list_prefix_list",
    ("int_vlan", "eigrpIpv6DistributeListDirection"): "eigrp_ipv6_distribute_list_direction",
    # --- OSPF on int_loopback (slice 0b_23) ---
    ("int_loopback", "ospf"): "enable_ospf",
    ("int_loopback", "ospfTag"): "ospf_tag",
    ("int_loopback", "OSPF_AREA_ID"): "ospf_area_id",
    ("int_loopback", "ospfAdvertiseSubnet"): "ospf_advertise_subnet",
    ("int_loopback", "ospfCost"): "ospf_cost",
    ("int_loopback", "ospfHelloInterval"): "ospf_hello_interval",
    ("int_loopback", "ospfDeadInterval"): "ospf_dead_interval",
    ("int_loopback", "ospfRetransmitInterval"): "ospf_retransmit_interval",
    ("int_loopback", "ospfTransmitDelay"): "ospf_transmit_delay",
    ("int_loopback", "ospfPriority"): "ospf_priority",
    ("int_loopback", "ospfMtuIgnore"): "ospf_mtu_ignore",
    ("int_loopback", "ospfShutdown"): "ospf_shutdown",
    ("int_loopback", "ospfNetworkType"): "ospf_network_type",
    ("int_loopback", "ospfBfdMode"): "ospf_bfd_mode",
    ("int_loopback", "ospfAuthentication"): "enable_ospf_auth",
    ("int_loopback", "OSPF_AUTH_KEY_ID"): "ospf_auth_key_id",
    ("int_loopback", "OSPF_AUTH_KEY"): "ospf_auth_key",
    ("int_loopback", "ospfAuthenticationKeyType"): "ospf_authentication_key_type",
    ("int_loopback", "ospfAuthenticationKey"): "ospf_authentication_key",
    # --- BFD on int_subif and int_vlan (slice 0b_24) ---
    ("int_subif", "bfdInterval"): "enable_bfd_interval",
    ("int_subif", "bfdTxInterval"): "bfd_tx_interval",
    ("int_subif", "bfdMinRxInterval"): "bfd_min_rx_interval",
    ("int_subif", "bfdMultiplier"): "bfd_multiplier",
    ("int_vlan", "bfdInterval"): "enable_bfd_interval",
    ("int_vlan", "bfdTxInterval"): "bfd_tx_interval",
    ("int_vlan", "bfdMinRxInterval"): "bfd_min_rx_interval",
    ("int_vlan", "bfdMultiplier"): "bfd_multiplier",
    ("int_vlan", "bfdEcho"): "disable_bfd_echo",
    # --- BFD interval on int_routed_host (lot smu020_routed_bfd) ---
    #
    # Declared only by the int_routed_host body served with SMU 4.3.1.0175006020, so the rows carry
    # `patch_versions` (see below); the 017 and 018 bodies, which report the same NDFC version, lack them.
    # The gate resets with "false" (measured live by a direct request); the three values declare no reset.
    ("int_routed_host", "bfdInterval"): "enable_bfd_interval",
    ("int_routed_host", "bfdTxInterval"): "bfd_tx_interval",
    ("int_routed_host", "bfdMinRxInterval"): "bfd_min_rx_interval",
    ("int_routed_host", "bfdMultiplier"): "bfd_multiplier",
    # --- EIGRP on int_loopback (slice 0b_25) ---
    #
    # EIGHT, not the family's thirteen. The INSTALLED parent -- int_loopback.template@27cd9ce7e671b5f3,
    # measured against the controller -- does not declare ENABLE_EIGRP_IPV6_ROUTING nor any of the
    # four distribute-list fields. Registering a field the parent does not declare is the
    # silent-drop failure this table exists to prevent: NDFC discards the unknown nvPair, the
    # module reports success, and the device gets nothing. Slice 0b_22's uniformity across the
    # three overlay parents is not evidence about this one.
    #
    # Every one of the seven CLI commands these eight produce was measured as ACCEPTED
    # (nxos64-cs.10.6.2.F.bin) through NDFC before this entry was added, including the two that
    # needed `feature bfd` and the two `no ...` forms.
    ("int_loopback", "eigrpProcessTag"): "eigrp_process_tag",
    ("int_loopback", "eigrpRouting"): "enable_eigrp_routing",
    ("int_loopback", "eigrpIpv4Passive"): "eigrp_ipv4_passive",
    ("int_loopback", "eigrpNoIpv4Passive"): "eigrp_no_ipv4_passive",
    ("int_loopback", "eigrpNoIpv6Passive"): "eigrp_no_ipv6_passive",
    ("int_loopback", "eigrpShutdown"): "enable_eigrp_shutdown",
    ("int_loopback", "eigrpBfd"): "enable_eigrp_bfd",
    ("int_loopback", "eigrpBfdDisable"): "disable_eigrp_bfd",
    # --- HSRP on int_vlan (slice 0b_26) ---
    #
    # The first three rows that sit on top of MODULE-NATIVE fields. enable_hsrp, hsrp_vip,
    # hsrp_group, preempt and hsrp_priority are already in the native SVI arg spec; the engine
    # contributes only these three, which it does not carry. So they cannot be exercised alone --
    # a round has to build a working HSRP group with the native fields first.
    #
    # int_vlan is the only parent of the four that declares HSRP. The template enforces the whole
    # dependency chain itself (six rules around :782-:830), including `lower cannot be greater
    # than upper` -- a relationship BETWEEN two fields that no per-field min/max can express and
    # the registry cannot declare. Not duplicated here; NDFC fails loudly on it.
    ("int_vlan", "hsrpPriorityForwardingThresholdLower"): "hsrp_priority_forwarding_threshold_lower",
    ("int_vlan", "hsrpPriorityForwardingThresholdUpper"): "hsrp_priority_forwarding_threshold_upper",
    ("int_vlan", "hsrpPreemptDelayMinimum"): "hsrp_preempt_delay_minimum",
    # --- HSRP IPv6 on int_vlan (slice 0b_27) ---
    #
    # Four rows for what was asked as one. HSRP_GROUPv6 cannot produce a line on its own: the
    # DSL's whole IPv6 block sits behind `if ipv6_vip:` (HSRP_VIPv6), and before that a bare
    # `except` clears ipv6_vip when PREFIXv6 is missing -- so without the prefix the block is
    # skipped SILENTLY. The chain is IPv6 + PREFIXv6 + HSRP_VIPv6, and only then does
    # HSRP_GROUPv6 have anything to change.
    #
    # IPv6 and PREFIXv6 are interface addressing, not HSRP, and they are here rather than in
    # svi_prof_spec because int_vlan names its prefix PREFIXv6 while int_subif and
    # int_routed_host name theirs IPv6_PREFIX. The native builder writes IPv6_PREFIX; making it
    # branch per parent is exactly what resolving by (parent, nvpair) avoids.
    #
    # The two address fields are ipV6Address in the template and go in as `string` -- the FIRST
    # two rows of the table that correspond to an address field. The module stops validating the
    # format; NDFC still does, with its own rules (`host address part cannot be all 0s`). That is
    # delegation, not fail-open -- but it is a precedent, and it does NOT resolve
    # DHCP_RELAY_SRC_INTF (type `interface`) or HSRP_SECONDARY_VIPS (struct list of 16).
    #
    # No collision: dcnm_intf_get_svi_payload writes ENABLE_HSRP, HSRP_GROUP, HSRP_PRIORITY,
    # HSRP_VERSION and HSRP_VIP by hand, none of these four.
    # IPv6 / PREFIXv6 WITHDRAWN from this slice -- measured defect, not a preference.
    #
    # Registering ("int_vlan", "IPv6") -> "ipv6_addr" made the engine's guard claim that public
    # key GLOBALLY, and it then rejected ipv6_addr on int_subif, where the NATIVE arg spec
    # supports it:
    #
    #     'ipv6_addr' is not supported on this interface (type 'sub_int', mode 'subint').
    #     No template metadata was queried and no change was sent.
    #
    # Two of test_dcnm_intf.py's subinterface tests caught it. A profile_key the native spec
    # already serves on OTHER parents cannot be registered for one parent: the guard is not
    # per-parent for the rejection path even though the binding is.
    #
    # test_gie_legacy_and_engine_never_collide did NOT catch this -- it checks whether the
    # REGISTERED parent's builder writes the nvPair by hand, and the SVI builder does not write
    # IPv6. The blind spot is the other parents' builders.
    #
    # SVI IPv6 addressing belongs in svi_prof_spec, where it already lives for int_subif and
    # int_loopback -- with the caveat that int_vlan names its prefix PREFIXv6 while the others
    # use IPv6_PREFIX, so the native path needs that mapping.
    ("int_vlan", "HSRP_VIPv6"): "hsrp_vipv6",
    ("int_vlan", "HSRP_GROUPv6"): "hsrp_groupv6",
    # --- split redirects + ND suppress-RA (slice 0b_28) ---
    #
    # Three fields on three parents. int_loopback declares none of them.
    #
    # DISABLE_IP_REDIRECTS is excluded deliberately: it is native (disable_ip_redirects has six
    # uses in the module). Registering it would repeat the ipv6_addr failure: gie_guarded_keys()
    # contains profile keys without parents, so it would claim the name globally. Check public
    # names in dcnm_interface.py before registering them. The three below have no native uses.
    #
    # The native field gates both split fields through IsShow="DISABLE_IP_REDIRECTS!=true"
    # and combines with them using OR. Its default differs: false on routed/subif, true on
    # int_vlan. That default caused the SVI blocker: on that parent, the split fields remain
    # hidden unless the run sends disable_ip_redirects: false.
    #
    # Unlike BFD and HSRP, each field has its own CLI line. The
    # routed_interface_redirects_disable child tests each value independently.
    ("int_routed_host", "ipv4Redirects"): "disable_ipv4_redirects",
    ("int_routed_host", "ipv6Redirects"): "disable_ipv6_redirects",
    ("int_routed_host", "ipv6NdSuppressRa"): "ipv6_nd_suppress_ra",
    ("int_subif", "ipv4Redirects"): "disable_ipv4_redirects",
    ("int_subif", "ipv6Redirects"): "disable_ipv6_redirects",
    ("int_subif", "ipv6NdSuppressRa"): "ipv6_nd_suppress_ra",
    ("int_vlan", "ipv4Redirects"): "disable_ipv4_redirects",
    ("int_vlan", "ipv6Redirects"): "disable_ipv6_redirects",
    ("int_vlan", "ipv6NdSuppressRa"): "ipv6_nd_suppress_ra",
    # --- Dampening on int_routed_host (slice 0b_6) ---
    #
    # Seven, on this parent only: int_subif, int_vlan and int_loopback declare none.
    #
    # These rows already existed in 0b_6 with `mechanism: child_pti`, but never reached the
    # table because they were absent from this allowlist; the generator silently skips
    # unselected rows. Their mechanism was corrected to passthrough in the existing slice.
    # An initial duplicate 0b_29 slice failed with "duplicate committed binding", as with
    # the eight BFD rows.
    #
    # This family cannot be validated on the device: C9300v NX-OS lacks `dampening`.
    # NDFC probes on NX-OS 10.5(5) lite and 10.6(2) full both returned "CLI command is
    # invalid"; the full image rejects it despite supporting EIGRP, so the limitation is not "lite".
    #
    # Controller validation remains possible: POST evaluates the template before deployment,
    # exercising all four dependency rules and allowing read-back. Device validation is
    # excluded because of the platform limitation, not because the run was omitted.
    #
    # This is the registry's deepest chain, with four levels and four template rules.
    # One rule links three registered fields ("reuse, suppress and max suppress must
    # be configured together"), unlike earlier batches. None of those rules is duplicated here.
    ("int_routed_host", "dampening"): "enable_dampening",
    ("int_routed_host", "dampeningHalfLife"): "dampening_half_life",
    ("int_routed_host", "dampeningReuse"): "dampening_reuse",
    ("int_routed_host", "dampeningSuppress"): "dampening_suppress",
    ("int_routed_host", "dampeningMaxSuppress"): "dampening_max_suppress",
    ("int_routed_host", "dampeningRestart"): "dampening_restart",
    ("int_routed_host", "dampeningRestartPenalty"): "dampening_restart_penalty",
    # --- ARP_TIMEOUT on the three overlay parents (slice 0b_30) ---
    #
    # The simplest registry case: one field, one child, one CLI line
    # (`interface_ip_arp_timeout_11_1` -> `ip arp timeout $$ARP_TIMEOUT$$`), without a boolean
    # gate, cross-field dependencies or IsShow. int_loopback does not declare it.
    #
    # `integer ARP_TIMEOUT { min=60; max=28800; }` is identical on all three, with no defaultValue.
    # The missing default caused the redirects batch to abort, but needs no engine change
    # here: exemption (3) in gie_validate_binding_value already accepts "" for an integer read
    # from HAVE, through the OSPF_COST path. This was checked in the code before registration.
    #
    # The device supports it: a probe sent `ip arp timeout 300` and the line
    # appeared, unlike dampening above, whose CLI is unavailable on this platform.
    #
    # OPEN: none of the three template bodies calls deleteChildTemplate for this child, and
    # emission is gated by `if arpTimeout != ""`. Sending "" does not request removal of an
    # existing child. This matches the residue left on a physical port during EIGRP testing,
    # so the three rows retain removal_semantics: unresolved until measured live.
    ("int_routed_host", "arpTimeout"): "arp_timeout",
    ("int_subif", "arpTimeout"): "arp_timeout",
    ("int_vlan", "arpTimeout"): "arp_timeout",
    # --- PIM, across all four parents (slice 0b_31) ---
    #
    # Eight rows with an uneven distribution; the distribution is the assertion:
    #     ENABLE_PIM_SPARSE        4   all four parents
    #     PIM_DR_PRIORITY          3   no int_loopback: a loopback does not elect a DR
    #     ENABLE_PIM_BFD_INSTANCE  1   declared only by int_routed_host
    #
    # One CLI line per field (pim_interface, interface_pim_dr_priority,
    # pim_bfd_instance_interface); all three children were installed and inspected.
    # Their output is not combined, unlike BFD, HSRP and dampening.
    #
    # All three are independent: no IsShow or addErrorReport connects them, and each has its
    # own `if`. Negative tests therefore target registry bounds rather than template rules,
    # as with ARP_TIMEOUT. The DSL does not require sparse-mode before dr-priority, so the
    # template can emit dr-priority alone. The device response remains a live-test question.
    #
    # Important boundary case: `if pimDrPriority != "" and pimDrPriority != "1"`.
    # Value 1 emits no line, and `min = 1` makes that value the lower bound.
    # No CLI at the lower bound is expected behavior, not a defect.
    #
    # PIM_DR_PRIORITY is `long` in the template and registered as `integer`:
    # _TYPE_TO_VALIDATOR does not recognize `long`; Python integers support 4294967295.
    # This is the first registry field whose template type is absent from that map.
    ("int_loopback", "ENABLE_PIM_SPARSE"): "enable_pim_sparse",
    ("int_routed_host", "ENABLE_PIM_SPARSE"): "enable_pim_sparse",
    ("int_subif", "ENABLE_PIM_SPARSE"): "enable_pim_sparse",
    ("int_vlan", "ENABLE_PIM_SPARSE"): "enable_pim_sparse",
    ("int_routed_host", "PIM_DR_PRIORITY"): "pim_dr_priority",
    ("int_subif", "PIM_DR_PRIORITY"): "pim_dr_priority",
    ("int_vlan", "PIM_DR_PRIORITY"): "pim_dr_priority",
    ("int_routed_host", "pimBfdInstance"): "enable_pim_bfd_instance",
    # --- IPv6 link-local on the three overlay parents (slice 0b_32) ---
    #
    # Three rows: int_loopback does not declare it. The installed child is
    # interface_ipv6_link_local_address_11_1 -> `ipv6 link-local $$IPV6_LINK_LOCAL$$`.
    #
    # The key is `IPv6_LINK_LOCAL`, with a lowercase v. The parent declares this spelling
    # and translates it when calling the child, which expects uppercase:
    #     ipv6LinkLocal = normalize(IPv6_LINK_LOCAL)   ->   {"IPV6_LINK_LOCAL": ipv6LinkLocal}
    # The module writes parent nvPairs, so it must use the parent's spelling. Copying the
    # child's spelling would make NDFC store an unread key: success reported, CLI absent.
    # This is the same distinction as PREFIXv6 versus IPv6_PREFIX.
    #
    # The template declares `ipV6Address`; register `string` with max_length 45, as for
    # HSRP_VIPv6. _TYPE_TO_VALIDATOR does not recognize `ipV6Address`, so registering that
    # type would make the binding unreachable through fail-closed validation, as `long`
    # would for PIM_DR_PRIORITY.
    #
    # Do not register ipv6_addr or ipv6_mask_len: they are native SVI arg-spec fields
    # (24 and 13 uses). Registering them would break int_subif and int_routed_host through
    # the global guard, as happened with ipv6_addr.
    ("int_routed_host", "ipv6LinkLocal"): "ipv6_link_local",
    ("int_subif", "ipv6LinkLocal"): "ipv6_link_local",
    ("int_vlan", "ipv6LinkLocal"): "ipv6_link_local",
    # --- MACSEC on int_routed_host (slice 0b_33) ---
    #
    # Four rows, only on this parent: it is the only one that declares them. IsShow gates
    # the three strings on the boolean, as with HSRP. Two strings are also IsMandatory when
    # enabled, providing the template rule for a negative test:
    # "MACsec keychain and policy are required when MACsec interface policy is enabled."
    #
    # These fields contain an enable flag and object names, not secrets: the strings refer to
    # a keychain and policy on the switch. Keep `no_log: false`; masking names would scrub
    # matching strings throughout Ansible output without protecting key material.
    # The material belongs to the keychain, which this module does not create.
    #
    # Parent and child names differ (MACSEC_KEY_CHAIN_NAME -> KEY_CHAIN_NAME, etc.).
    # The parent translates them; these rows use parent names, as with IPv6_LINK_LOCAL.
    #
    # The macsec_fallback_interface child has two branches, with and without fallback.
    # A single live run exercises only one.
    #
    # Measured live (nxos64-cs.10.6.2.F): `feature macsec` was already enabled,
    # the CLI was supported and applied, and `system-default-macsec-policy` already existed.
    #
    # Validation is asymmetric: an unknown policy causes a 500 with "Failed to find policy",
    # but an unknown keychain is accepted and applied, leaving a dangling reference without
    # a warning. See phase44.
    ("int_routed_host", "macsecInterfacePolicy"): "enable_macsec_interface_policy",
    ("int_routed_host", "macsecKeyChainName"): "macsec_key_chain_name",
    ("int_routed_host", "macsecPolicyName"): "macsec_policy_name",
    ("int_routed_host", "macsecFallbackKeyChainName"): "macsec_fallback_key_chain_name",
    # --- Batch 2: three unrelated fields on two parents (slice 0b_34) ---
    #
    # IPV4_ACL_IN on int_vlan reuses the public key already present on int_routed_host.
    # This is why bindings are keyed by (parent, nvpair), not by name alone.
    # Parent and child spellings differ again: the parent declares IPV4_ACL_IN and passes
    # {"IPV4_ACL": ipv4AclIn} to the child (int_vlan:1641). Use the parent's spelling.
    # Verification also needs care: NDFC lowercases the ACL name, while NX-OS `include`
    # is case-sensitive. Searching for the original spelling may return nothing.
    ("int_vlan", "ipv4AclIn"): "ipv4_acl_in",
    # PRIVATE_VLAN_MAPPING is `integerRange` in the template, another type absent from
    # _TYPE_TO_VALIDATOR after PIM's `long` and link-local's `ipV6Address`. Register `string`,
    # without copying numeric bounds: the value is a list or range ("3194,3196" / "3194-3196",
    # according to Description). NDFC applies 1..4094 to each VLAN ID. Adding min/max here
    # would compare a string against an integer.
    ("int_vlan", "privateVlanMapping"): "private_vlan_mapping",
    # ENABLE_VPC_PEER_LINK emits two lines: `vpc peer-link` and
    # `spanning-tree port type network`. It takes precedence over the BPDU guard branch
    # (:653-655). This parent also declares the registered SPANNING_TREE_PORT_TYPE field,
    # but an explicit `pass` (:670) ignores that field when peer-link is true.
    # The omission is silent: changed=True, `network` on the device, and no mention of the
    # requested `edge`. This resembles PIM_DR_PRIORITY's silent value 1, except that here
    # the ignored value was explicitly requested.
    #
    # Two template rules (:450, :457) provide negative test cases.
    #
    # Validated live on a lab vPC pair, using a disposable Po510 on
    # Eth1/7-1/8. An earlier comment incorrectly excluded device validation based on
    # observations from a lab leaf that is not a vPC peer. Testing the actual pair showed:
    #
    #   NX-OS rejects a second peer-link in the domain; NDFC does not check this:
    #       ERROR: Operation failed: [vPC Peer-link has already been configured on po500]
    #   The error identifies each switch and deployment returns 500. The device enforces
    #   consistency, not the controller, complementing the keychain/ACL/link-local cases
    #   where NDFC accepted nonexistent or out-of-range objects.
    #
    #   Application is partial, which is what made the binding measurable on the device:
    #   `spanning-tree port type network` (:654) reaches it, but `vpc peer-link` (:686) does
    #   not. Rejection occurs at command #12, leaving earlier commands applied.
    #
    #   Two settings are silently ignored, as demonstrated by a control:
    #       peer-link false -> `spanning-tree port type normal` + `... bpduguard enable`
    #       peer-link true  -> neither; `... port type network` appears instead
    #   Without the control, missing CLI could also mean the field has no effect at all.
    #   Code inspection shows the same behavior for BPDUFILTER_ENABLED (:660).
    #
    #   The discard is not detectable from any layer. NDFC stores the requested
    #   SPANNING_TREE_PORT_TYPE: "normal", while its own pendingConfig emits `network`
    #   (observed with forceShowRun=true) -- the same template generates both. So on a pair
    #   without an existing peer-link, controller and device would agree and the interface
    #   would read In-Sync with the requested value stored and never applied.
    #
    #   Reapplying returns `replaced: []`: intent converges, but the device rejects deployment.
    #   Omitting the key preserves the stored "true". After restoration, both peers matched
    #   their original configuration line for line and were In-Sync with empty pendingConfig.
    #
    #   Successful `vpc peer-link` deployment was not measured: the lab has one pair and its
    #   domain already has a peer-link. This is a topology limit, not missing binding coverage.
    ("int_port_channel_trunk_host", "ENABLE_VPC_PEER_LINK"): "enable_vpc_peer_link",
    # SMU 4.3.1.0175006017 new fields, first increment (slice 0b_37). Read from the 017 bodies; not measured live.
    ("int_routed_host", "CDP_ENABLE"): "enable_cdp",
    ("int_routed_host", "evpnMultisiteDciTracking"): "enable_evpn_multisite_dci_tracking",
    ("int_routed_host", "ospfRetransmitInterval"): "ospf_retransmit_interval",
    ("int_access_host", "loggingEventPortLinkStatus"): "logging_event_port_link_status",
    ("int_subif", "pimBfdInstance"): "enable_pim_bfd_instance",
    # SMU 4.3.1.0175006017 loopback EIGRP fields (slice 0b_38). The 017 int_loopback body declares them as the routed,
    # subinterface and SVI parents do; the keys are those of slice 0b_22. Read from the 017 body; not measured live.
    ("int_loopback", "eigrpIpv6Routing"): "enable_eigrp_ipv6_routing",
    ("int_loopback", "eigrpIpv4DistributeListPrefixList"): "eigrp_ipv4_distribute_list_prefix_list",
    ("int_loopback", "eigrpIpv4DistributeListDirection"): "eigrp_ipv4_distribute_list_direction",
    ("int_loopback", "eigrpIpv6DistributeListPrefixList"): "eigrp_ipv6_distribute_list_prefix_list",
    ("int_loopback", "eigrpIpv6DistributeListDirection"): "eigrp_ipv6_distribute_list_direction",
    # SMU 4.3.1.0175006017 PIM BFD instance on the routed port-channel (slice 0b_39). Read from the 017 body; not
    # measured live.
    ("int_l3_port_channel", "pimBfdInstance"): "enable_pim_bfd_instance",
    # The OSPF family on the routed port-channel (slice 0b_40), the int_routed_host contracts on the identical 017
    # declarations. Read from the 017 body; not measured live.
    ("int_l3_port_channel", "ospf"): "enable_ospf",
    ("int_l3_port_channel", "ospfTag"): "ospf_tag",
    ("int_l3_port_channel", "OSPF_AREA_ID"): "ospf_area_id",
    ("int_l3_port_channel", "ospfAuthentication"): "enable_ospf_auth",
    ("int_l3_port_channel", "OSPF_AUTH_KEY_ID"): "ospf_auth_key_id",
    ("int_l3_port_channel", "OSPF_AUTH_KEY"): "ospf_auth_key",
    ("int_l3_port_channel", "ospfAuthenticationKeyType"): "ospf_authentication_key_type",
    ("int_l3_port_channel", "ospfAuthenticationKey"): "ospf_authentication_key",
    ("int_l3_port_channel", "ospfPassiveMode"): "ospf_passive_mode",
    ("int_l3_port_channel", "ospfCost"): "ospf_cost",
    ("int_l3_port_channel", "ospfMtuIgnore"): "ospf_mtu_ignore",
    ("int_l3_port_channel", "ospfHelloInterval"): "ospf_hello_interval",
    ("int_l3_port_channel", "ospfDeadInterval"): "ospf_dead_interval",
    ("int_l3_port_channel", "ospfShutdown"): "ospf_shutdown",
    ("int_l3_port_channel", "ospfTransmitDelay"): "ospf_transmit_delay",
    ("int_l3_port_channel", "ospfRetransmitInterval"): "ospf_retransmit_interval",
    ("int_l3_port_channel", "ospfPriority"): "ospf_priority",
    ("int_l3_port_channel", "ospfNetworkType"): "ospf_network_type",
    ("int_l3_port_channel", "ospfBfdMode"): "ospf_bfd_mode",
    # PIM sparse mode and DR priority on the routed port-channel (slice 0b_41), the int_routed_host contracts. Read from
    # the 017 body; not measured live.
    ("int_l3_port_channel", "ENABLE_PIM_SPARSE"): "enable_pim_sparse",
    ("int_l3_port_channel", "PIM_DR_PRIORITY"): "pim_dr_priority",
    # EIGRP on the routed port-channel (slice 0b_42), the contracts of the other four EIGRP parents, passive options
    # without a reset included. Read from the 017 body; not measured live.
    ("int_l3_port_channel", "eigrpProcessTag"): "eigrp_process_tag",
    ("int_l3_port_channel", "eigrpRouting"): "enable_eigrp_routing",
    ("int_l3_port_channel", "eigrpIpv6Routing"): "enable_eigrp_ipv6_routing",
    ("int_l3_port_channel", "eigrpIpv4Passive"): "eigrp_ipv4_passive",
    ("int_l3_port_channel", "eigrpNoIpv4Passive"): "eigrp_no_ipv4_passive",
    ("int_l3_port_channel", "eigrpNoIpv6Passive"): "eigrp_no_ipv6_passive",
    ("int_l3_port_channel", "eigrpShutdown"): "enable_eigrp_shutdown",
    ("int_l3_port_channel", "eigrpBfd"): "enable_eigrp_bfd",
    ("int_l3_port_channel", "eigrpBfdDisable"): "disable_eigrp_bfd",
    ("int_l3_port_channel", "eigrpIpv4DistributeListPrefixList"): "eigrp_ipv4_distribute_list_prefix_list",
    ("int_l3_port_channel", "eigrpIpv4DistributeListDirection"): "eigrp_ipv4_distribute_list_direction",
    ("int_l3_port_channel", "eigrpIpv6DistributeListPrefixList"): "eigrp_ipv6_distribute_list_prefix_list",
    ("int_l3_port_channel", "eigrpIpv6DistributeListDirection"): "eigrp_ipv6_distribute_list_direction",
    # BFD echo, ARP timeout and inbound ACL on the routed port-channel (lot rp1), the int_routed_host contracts.
    # Read from the patched body; not measured live.
    ("int_l3_port_channel", "bfdEcho"): "disable_bfd_echo",
    ("int_l3_port_channel", "arpTimeout"): "arp_timeout",
    ("int_l3_port_channel", "ipv4AclIn"): "ipv4_acl_in",
    # MACsec on the routed port-channel (lot rp2), the int_routed_host contracts. The parent passes the values to its
    # members, which render the lines. Read from the patched body; not measured live.
    ("int_l3_port_channel", "macsecInterfacePolicy"): "enable_macsec_interface_policy",
    ("int_l3_port_channel", "macsecKeyChainName"): "macsec_key_chain_name",
    ("int_l3_port_channel", "macsecPolicyName"): "macsec_policy_name",
    ("int_l3_port_channel", "macsecFallbackKeyChainName"): "macsec_fallback_key_chain_name",
    # IPv6 addressing, link-local, ND suppress-RA and redirects on the routed port-channel (lot rp3). The address pair
    # and the combined redirect option reuse native public keys (GIE_NATIVE_ELSEWHERE_KEYS) and carry the rules in
    # GIE_PAIRED_NVPAIRS and GIE_SUPERSEDING_ALIASES. Read from the patched body; not measured live.
    ("int_l3_port_channel", "IPv6"): "ipv6_addr",
    ("int_l3_port_channel", "IPv6_PREFIX"): "ipv6_mask_len",
    ("int_l3_port_channel", "ipv6LinkLocal"): "ipv6_link_local",
    ("int_l3_port_channel", "ipv6NdSuppressRa"): "ipv6_nd_suppress_ra",
    ("int_l3_port_channel", "DISABLE_IP_REDIRECTS"): "disable_ip_redirects",
    ("int_l3_port_channel", "ipv4Redirects"): "disable_ipv4_redirects",
    ("int_l3_port_channel", "ipv6Redirects"): "disable_ipv6_redirects",
    # Priority flow control on seven parents, the QoS and queuing policies of the Ethernet dot1q-tunnel parent and the
    # routed port-channel policy statistics (lot rp4). enable_pfc and queuing_policy are native elsewhere
    # (GIE_NATIVE_ELSEWHERE_KEYS). Read from the patched bodies; not measured live.
    ("int_routed_host", "ENABLE_PFC"): "enable_pfc",
    ("int_dot1q_tunnel_host", "ENABLE_PFC"): "enable_pfc",
    ("int_l3_port_channel", "ENABLE_PFC"): "enable_pfc",
    ("int_port_channel_dot1q_tunnel_host", "ENABLE_PFC"): "enable_pfc",
    ("int_vpc_trunk_host", "ENABLE_PFC"): "enable_pfc",
    ("int_vpc_access_host", "ENABLE_PFC"): "enable_pfc",
    ("int_vpc_dot1q_tunnel", "ENABLE_PFC"): "enable_pfc",
    ("int_dot1q_tunnel_host", "ENABLE_QOS"): "enable_qos",
    ("int_dot1q_tunnel_host", "QOS_POLICY"): "qos_policy",
    ("int_dot1q_tunnel_host", "QUEUING_POLICY"): "queuing_policy",
    ("int_l3_port_channel", "qosStatsSuppressed"): "disable_qos_stats",
    ("int_l3_port_channel", "queuingStats"): "disable_queuing_stats",
    # NetFlow on twelve parents and the sampler on int_vlan (lot rp5). enable_netflow and netflow_monitor are native on
    # the SVI and FEX profiles (GIE_NATIVE_ELSEWHERE_KEYS). Read from the patched bodies; not measured live.
    ("int_trunk_host", "ENABLE_NETFLOW"): "enable_netflow",
    ("int_trunk_host", "NETFLOW_MONITOR"): "netflow_monitor",
    ("int_trunk_host", "NETFLOW_SAMPLER"): "netflow_sampler",
    ("int_access_host", "ENABLE_NETFLOW"): "enable_netflow",
    ("int_access_host", "NETFLOW_MONITOR"): "netflow_monitor",
    ("int_access_host", "NETFLOW_SAMPLER"): "netflow_sampler",
    ("int_routed_host", "ENABLE_NETFLOW"): "enable_netflow",
    ("int_routed_host", "NETFLOW_MONITOR"): "netflow_monitor",
    ("int_routed_host", "NETFLOW_SAMPLER"): "netflow_sampler",
    ("int_dot1q_tunnel_host", "ENABLE_NETFLOW"): "enable_netflow",
    ("int_dot1q_tunnel_host", "NETFLOW_MONITOR"): "netflow_monitor",
    ("int_dot1q_tunnel_host", "NETFLOW_SAMPLER"): "netflow_sampler",
    ("int_port_channel_trunk_host", "ENABLE_NETFLOW"): "enable_netflow",
    ("int_port_channel_trunk_host", "NETFLOW_MONITOR"): "netflow_monitor",
    ("int_port_channel_trunk_host", "NETFLOW_SAMPLER"): "netflow_sampler",
    ("int_port_channel_access_host", "ENABLE_NETFLOW"): "enable_netflow",
    ("int_port_channel_access_host", "NETFLOW_MONITOR"): "netflow_monitor",
    ("int_port_channel_access_host", "NETFLOW_SAMPLER"): "netflow_sampler",
    ("int_l3_port_channel", "ENABLE_NETFLOW"): "enable_netflow",
    ("int_l3_port_channel", "NETFLOW_MONITOR"): "netflow_monitor",
    ("int_l3_port_channel", "NETFLOW_SAMPLER"): "netflow_sampler",
    ("int_port_channel_dot1q_tunnel_host", "ENABLE_NETFLOW"): "enable_netflow",
    ("int_port_channel_dot1q_tunnel_host", "NETFLOW_MONITOR"): "netflow_monitor",
    ("int_port_channel_dot1q_tunnel_host", "NETFLOW_SAMPLER"): "netflow_sampler",
    ("int_vpc_trunk_host", "ENABLE_NETFLOW"): "enable_netflow",
    ("int_vpc_trunk_host", "NETFLOW_MONITOR"): "netflow_monitor",
    ("int_vpc_trunk_host", "NETFLOW_SAMPLER"): "netflow_sampler",
    ("int_vpc_access_host", "ENABLE_NETFLOW"): "enable_netflow",
    ("int_vpc_access_host", "NETFLOW_MONITOR"): "netflow_monitor",
    ("int_vpc_access_host", "NETFLOW_SAMPLER"): "netflow_sampler",
    ("int_vpc_dot1q_tunnel", "ENABLE_NETFLOW"): "enable_netflow",
    ("int_vpc_dot1q_tunnel", "NETFLOW_MONITOR"): "netflow_monitor",
    ("int_vpc_dot1q_tunnel", "NETFLOW_SAMPLER"): "netflow_sampler",
    ("int_subif", "ENABLE_NETFLOW"): "enable_netflow",
    ("int_subif", "NETFLOW_MONITOR"): "netflow_monitor",
    ("int_subif", "NETFLOW_SAMPLER"): "netflow_sampler",
    ("int_vlan", "NETFLOW_SAMPLER"): "netflow_sampler",
    # Trunk port-channel reset-skip default (slice rs1): the value a member takes when it joins. Existing members keep theirs.
    ("int_port_channel_trunk_host", "linkTransmitResetSkip"): "link_transmit_reset_skip",
    # Existing vPC peer-link parent (slice pl1). Read from the 017 body; not measured live.
    ("int_vpc_peer_link_po", "ENABLE_QOS"): "enable_qos",
    ("int_vpc_peer_link_po", "QOS_POLICY"): "qos_policy",
    ("int_vpc_peer_link_po", "qosStatsSuppressed"): "disable_qos_stats",
    ("int_vpc_peer_link_po", "spanningTreePortType"): "spanning_tree_port_type",
    # Existing ToR-uplink vPC parent on the leaf pair (slice ul1). Read from the template bodies; no value change measured.
    ("int_vpc_uplink_access", "ENABLE_QOS"): "enable_qos",
    ("int_vpc_uplink_access", "QOS_POLICY"): "qos_policy",
    ("int_vpc_uplink_access", "qosStatsSuppressed"): "disable_qos_stats",
    ("int_vpc_uplink_access", "spanningTreePortType"): "spanning_tree_port_type",
    ("int_vpc_uplink_access", "ENABLE_STORM_CONTROL"): "enable_storm_control",
    ("int_vpc_uplink_access", "STORM_CONTROL_ACTION"): "storm_control_action",
    ("int_vpc_uplink_access", "STORM_CONTROL_BCAST_LEVEL_PERCENT"): "storm_control_broadcast_level_percent",
    ("int_vpc_uplink_access", "STORM_CONTROL_MCAST_LEVEL_PERCENT"): "storm_control_multicast_level_percent",
    ("int_vpc_uplink_access", "STORM_CONTROL_UCAST_LEVEL_PERCENT"): "storm_control_unicast_level_percent",
    ("int_vpc_uplink_access", "STORM_CONTROL_BCAST_LEVEL_PPS"): "storm_control_broadcast_level_pps",
    ("int_vpc_uplink_access", "STORM_CONTROL_MCAST_LEVEL_PPS"): "storm_control_multicast_level_pps",
    ("int_vpc_uplink_access", "STORM_CONTROL_UCAST_LEVEL_PPS"): "storm_control_unicast_level_pps",
    # CDP and LLDP on parents whose native profile did not accept them (lot a4_1_discovery). Read from the captured
    # bodies; not measured live; no reset_wire.
    ("int_dot1q_tunnel_host", "lldpTransmit"): "disable_lldp_transmit",
    ("int_dot1q_tunnel_host", "lldpReceive"): "disable_lldp_receive",
    ("int_l3_port_channel", "CDP_ENABLE"): "enable_cdp",
    ("int_l3_port_channel", "lldpTransmit"): "disable_lldp_transmit",
    ("int_l3_port_channel", "lldpReceive"): "disable_lldp_receive",
    ("int_port_channel_dot1q_tunnel_host", "CDP_ENABLE"): "enable_cdp",
    # Dampening on the routed port-channel (lot a4_2_l3po_dampening), the int_routed_host contracts of slice 0b_6 without
    # their resets. Read from the 017 body; not measured live; not validatable on NX-OSv.
    ("int_l3_port_channel", "dampening"): "enable_dampening",
    ("int_l3_port_channel", "dampeningHalfLife"): "dampening_half_life",
    ("int_l3_port_channel", "dampeningReuse"): "dampening_reuse",
    ("int_l3_port_channel", "dampeningSuppress"): "dampening_suppress",
    ("int_l3_port_channel", "dampeningMaxSuppress"): "dampening_max_suppress",
    ("int_l3_port_channel", "dampeningRestart"): "dampening_restart",
    ("int_l3_port_channel", "dampeningRestartPenalty"): "dampening_restart_penalty",
    # LACP on the dot1q-tunnel port-channel (lot a4_3_lacp), the native keys of the trunk and access port-channel profiles
    # (listed in GIE_NATIVE_ELSEWHERE_KEYS). Read from the 017 body; not measured live; no reset_wire.
    ("int_port_channel_dot1q_tunnel_host", "DISABLE_LACP_SUSPEND"): "disable_lacp_suspend_individual",
    ("int_port_channel_dot1q_tunnel_host", "LACP_PORT_PRIO"): "lacp_port_priority",
    ("int_port_channel_dot1q_tunnel_host", "LACP_RATE"): "lacp_rate",
    # Spanning-tree and port-protection fields (lot a4_4_stp_protection). orphan_port is native on the trunk and access
    # profiles (GIE_NATIVE_ELSEWHERE_KEYS). Read from the captured bodies; not measured live; no reset_wire.
    ("int_trunk_host", "ENABLE_ERRDISABLE_ACL"): "enable_errdisable_acl",
    ("int_trunk_host", "BPDUFILTER_ENABLED"): "bpdu_filter",
    ("int_trunk_host", "LINK_TYPE"): "spanning_tree_link_type",
    ("int_access_host", "ENABLE_ERRDISABLE_ACL"): "enable_errdisable_acl",
    ("int_access_host", "BPDUFILTER_ENABLED"): "bpdu_filter",
    ("int_access_host", "LINK_TYPE"): "spanning_tree_link_type",
    ("int_dot1q_tunnel_host", "ENABLE_ORPHAN_PORT"): "orphan_port",
    ("int_dot1q_tunnel_host", "ENABLE_ERRDISABLE_ACL"): "enable_errdisable_acl",
    ("int_dot1q_tunnel_host", "BPDUFILTER_ENABLED"): "bpdu_filter",
    ("int_dot1q_tunnel_host", "LINK_TYPE"): "spanning_tree_link_type",
    ("int_port_channel_trunk_host", "BPDUFILTER_ENABLED"): "bpdu_filter",
    ("int_port_channel_trunk_host", "LINK_TYPE"): "spanning_tree_link_type",
    ("int_port_channel_access_host", "BPDUFILTER_ENABLED"): "bpdu_filter",
    ("int_port_channel_access_host", "LINK_TYPE"): "spanning_tree_link_type",
    ("int_port_channel_dot1q_tunnel_host", "BPDUFILTER_ENABLED"): "bpdu_filter",
    ("int_port_channel_dot1q_tunnel_host", "LINK_TYPE"): "spanning_tree_link_type",
    ("int_port_channel_dot1q_tunnel_host", "ENABLE_ORPHAN_PORT"): "orphan_port",
    ("int_vpc_trunk_host", "BPDUFILTER_ENABLED"): "bpdu_filter",
    ("int_vpc_trunk_host", "LINK_TYPE"): "spanning_tree_link_type",
    ("int_vpc_access_host", "BPDUFILTER_ENABLED"): "bpdu_filter",
    ("int_vpc_access_host", "LINK_TYPE"): "spanning_tree_link_type",
    ("int_vpc_dot1q_tunnel", "BPDUFILTER_ENABLED"): "bpdu_filter",
    ("int_vpc_dot1q_tunnel", "LINK_TYPE"): "spanning_tree_link_type",
    # Link settings (lot a4_5_link_settings). duplex is native on the other profiles (GIE_NATIVE_ELSEWHERE_KEYS).
    # Read from the captured bodies; not measured live; no reset_wire.
    ("int_trunk_host", "NEGOTIATE_AUTO"): "negotiate_auto",
    ("int_trunk_host", "BANDWIDTH"): "bandwidth",
    ("int_trunk_host", "INHERIT_BW"): "inherit_bandwidth",
    ("int_trunk_host", "DEBOUNCE_TIMER"): "debounce_timer",
    ("int_trunk_host", "DEBOUNCE_LINKUP_TIMER"): "debounce_linkup_timer",
    ("int_access_host", "NEGOTIATE_AUTO"): "negotiate_auto",
    ("int_access_host", "BANDWIDTH"): "bandwidth",
    ("int_access_host", "INHERIT_BW"): "inherit_bandwidth",
    ("int_access_host", "DEBOUNCE_TIMER"): "debounce_timer",
    ("int_access_host", "DEBOUNCE_LINKUP_TIMER"): "debounce_linkup_timer",
    ("int_dot1q_tunnel_host", "NEGOTIATE_AUTO"): "negotiate_auto",
    ("int_dot1q_tunnel_host", "BANDWIDTH"): "bandwidth",
    ("int_dot1q_tunnel_host", "INHERIT_BW"): "inherit_bandwidth",
    ("int_dot1q_tunnel_host", "DEBOUNCE_TIMER"): "debounce_timer",
    ("int_dot1q_tunnel_host", "DEBOUNCE_LINKUP_TIMER"): "debounce_linkup_timer",
    ("int_port_channel_trunk_host", "NEGOTIATE_AUTO"): "negotiate_auto",
    ("int_port_channel_trunk_host", "BANDWIDTH"): "bandwidth",
    ("int_port_channel_trunk_host", "INHERIT_BW"): "inherit_bandwidth",
    ("int_port_channel_access_host", "NEGOTIATE_AUTO"): "negotiate_auto",
    ("int_port_channel_access_host", "BANDWIDTH"): "bandwidth",
    ("int_port_channel_access_host", "INHERIT_BW"): "inherit_bandwidth",
    ("int_port_channel_dot1q_tunnel_host", "NEGOTIATE_AUTO"): "negotiate_auto",
    ("int_port_channel_dot1q_tunnel_host", "PORT_DUPLEX_MODE"): "duplex",
    ("int_port_channel_dot1q_tunnel_host", "BANDWIDTH"): "bandwidth",
    ("int_port_channel_dot1q_tunnel_host", "INHERIT_BW"): "inherit_bandwidth",
    ("int_vpc_trunk_host", "NEGOTIATE_AUTO"): "negotiate_auto",
    ("int_vpc_trunk_host", "PORT_DUPLEX_MODE"): "duplex",
    ("int_vpc_trunk_host", "BANDWIDTH"): "bandwidth",
    ("int_vpc_trunk_host", "INHERIT_BW"): "inherit_bandwidth",
    ("int_vpc_access_host", "NEGOTIATE_AUTO"): "negotiate_auto",
    ("int_vpc_access_host", "PORT_DUPLEX_MODE"): "duplex",
    ("int_vpc_access_host", "BANDWIDTH"): "bandwidth",
    ("int_vpc_access_host", "INHERIT_BW"): "inherit_bandwidth",
    ("int_vpc_dot1q_tunnel", "NEGOTIATE_AUTO"): "negotiate_auto",
    ("int_vpc_dot1q_tunnel", "PORT_DUPLEX_MODE"): "duplex",
    ("int_vpc_dot1q_tunnel", "BANDWIDTH"): "bandwidth",
    ("int_vpc_dot1q_tunnel", "INHERIT_BW"): "inherit_bandwidth",
    # VLAN mapping on the three trunk parents (slice vm1). The entries are a typed list (struct_list).
    ("int_trunk_host", "enableVlanMapping"): "enable_vlan_mapping",
    ("int_trunk_host", "vlanMappingEntries"): "vlan_mapping_entries",
    ("int_port_channel_trunk_host", "enableVlanMapping"): "enable_vlan_mapping",
    ("int_port_channel_trunk_host", "vlanMappingEntries"): "vlan_mapping_entries",
    ("int_vpc_trunk_host", "enableVlanMapping"): "enable_vlan_mapping",
    ("int_vpc_trunk_host", "vlanMappingEntries"): "vlan_mapping_entries",
    # DHCP relay servers on the routed Ethernet, routed port-channel and subinterface parents (slice dr1), a typed list.
    ("int_routed_host", "dhcpServers"): "dhcp_servers",
    ("int_l3_port_channel", "dhcpServers"): "dhcp_servers",
    ("int_subif", "dhcpServers"): "dhcp_servers",
}

# Runtime helpers emitted verbatim after the table. Kept as one literal block so the
# generated artifact stays byte-identical for identical inputs and so the helpers and the
# indexes they read cannot drift apart: editing one without the other is not possible here.
#
# WHY THE TABLE OWNS THE INDEXES. The engine used to derive the same structures on every
# call, and every one of those derivations is a full pass over the table. They are built
# here, once, because this is the module the table lives in -- the engine keeps the policy
# (which mechanism is generic) and reads structure, which is the split it already had.
RUNTIME_HELPERS = '''
# --- Structural indexes ---------------------------------------------------------------
# Built ONCE, at import, from BINDING_TABLE. The registry is packaged static data: no
# runtime path replaces the table, so nothing here watches for a replacement. There is
# deliberately NO per-lookup fingerprint, hash or rescan -- that would reintroduce the
# full-table work these indexes exist to remove. A test that swaps BINDING_TABLE must call
# rebuild_binding_indexes() explicitly, or it is exercising the previous table.
#
# Behaviour preserved exactly, not approximated:
#   * a (parent, key) that appears more than once maps to None, so an AMBIGUOUS lookup and
#     a MISSING one both answer None, as the scanning implementation did. Duplicates are
#     never resolved first-wins or last-wins, and never raise at import;
#   * rows are stored BY REFERENCE, so a resolved binding is still the original row object;
#   * registry-wide collections are built over EVERY row, including a duplicated one, which
#     is what the scanning comprehensions did;
#   * per-parent selections are built from UNAMBIGUOUS rows only, ordered by profile key,
#     which is what `sorted(registered_profile_keys(p))` + `resolve_binding()` produced.
_BINDING_BY_PROFILE_KEY = {}
_BINDING_BY_NVPAIR = {}
_PROFILE_KEYS_BY_PARENT = {}
_PROFILE_KEYS_BY_MECHANISM = {}
_PARENT_MECHANISM_KEYS = {}
_PARENT_MECHANISM_BINDINGS = {}
_ALL_PROFILE_KEYS = frozenset()
_NO_LOG_PROFILE_KEYS = frozenset()


def rebuild_binding_indexes():
    """Rebuild every structural index from the CURRENT value of BINDING_TABLE.

    Called once below, at import. A test that replaces BINDING_TABLE must call this
    explicitly and rebuild again on teardown; see tests/unit/modules/dcnm/dcnm_interface/test_binding_contracts.py.
    """
    global _BINDING_BY_PROFILE_KEY, _BINDING_BY_NVPAIR, _PROFILE_KEYS_BY_PARENT
    global _PROFILE_KEYS_BY_MECHANISM, _PARENT_MECHANISM_KEYS, _PARENT_MECHANISM_BINDINGS
    global _ALL_PROFILE_KEYS, _NO_LOG_PROFILE_KEYS

    by_profile_key = {}
    by_nvpair = {}
    keys_by_parent = {}
    all_keys = set()
    no_log_keys = set()
    keys_by_mechanism = {}
    for binding in BINDING_TABLE:
        parent = binding['parent_template']
        profile_key = binding['profile_key']
        identity = (parent, profile_key)
        nvpair_identity = (parent, binding['parent_nvpair'])
        by_profile_key[identity] = None if identity in by_profile_key else binding
        by_nvpair[nvpair_identity] = None if nvpair_identity in by_nvpair else binding
        keys_by_parent.setdefault(parent, set()).add(profile_key)
        all_keys.add(profile_key)
        if binding.get('no_log'):
            no_log_keys.add(profile_key)
        keys_by_mechanism.setdefault(binding.get('mechanism'), set()).add(profile_key)

    parent_mechanism_bindings = {}
    for parent, profile_keys in keys_by_parent.items():
        for profile_key in sorted(profile_keys):
            binding = by_profile_key[(parent, profile_key)]
            if binding is None:
                continue  # duplicated on this parent: resolves to None, so it is not selected
            parent_mechanism_bindings.setdefault(
                (parent, binding.get('mechanism')), []).append(binding)

    _BINDING_BY_PROFILE_KEY = by_profile_key
    _BINDING_BY_NVPAIR = by_nvpair
    _PROFILE_KEYS_BY_PARENT = {p: frozenset(k) for p, k in keys_by_parent.items()}
    _PROFILE_KEYS_BY_MECHANISM = {m: frozenset(k) for m, k in keys_by_mechanism.items()}
    _PARENT_MECHANISM_BINDINGS = {k: tuple(v) for k, v in parent_mechanism_bindings.items()}
    _PARENT_MECHANISM_KEYS = {
        k: frozenset(b['profile_key'] for b in v) for k, v in _PARENT_MECHANISM_BINDINGS.items()
    }
    _ALL_PROFILE_KEYS = frozenset(all_keys)
    _NO_LOG_PROFILE_KEYS = frozenset(no_log_keys)


def registered_profile_keys(parent_template):
    """Public profile keys registered for a parent (thin: exact set, no name heuristic)."""
    return set(_PROFILE_KEYS_BY_PARENT.get(parent_template, ()))


def resolve_binding(parent_template, profile_key):
    """Exactly one binding for (parent_template, profile_key), or None."""
    return _BINDING_BY_PROFILE_KEY.get((parent_template, profile_key))


def resolve_by_nvpair(parent_template, parent_nvpair):
    """Exactly one binding for (parent_template, parent_nvpair), or None."""
    return _BINDING_BY_NVPAIR.get((parent_template, parent_nvpair))


def string_compare(parent_template, parent_nvpair):
    """Comparison category of a registered STRING binding, qualified by its parent template.

    'exact' (secrets and case-sensitive names: the case is part of the value), 'casefold'
    (case-insensitive by semantics, for example IPv6 text), 'case_irrelevant' (numeric or
    dotted text) or 'unverified' (the case semantics are not established; the legacy
    comparison is kept). None for an unregistered, ambiguous or non-string binding.
    """
    binding = _BINDING_BY_NVPAIR.get((parent_template, parent_nvpair))
    return binding.get('string_compare') if binding else None


def all_registered_profile_keys():
    """Every public profile key in the registry, across all parents. A fresh set."""
    return set(_ALL_PROFILE_KEYS)


def profile_keys_by_mechanism(mechanism):
    """Every public profile key registered with `mechanism`, all parents. A fresh set."""
    return set(_PROFILE_KEYS_BY_MECHANISM.get(mechanism, ()))


def no_log_profile_keys():
    """Profile keys the registry marks `no_log`.

    The frozenset is shared rather than copied: it is immutable, so a caller cannot reach
    back into the index through it, which is the reason the mutable helpers above copy.
    """
    return _NO_LOG_PROFILE_KEYS


def parent_profile_keys_by_mechanism(parent_template, mechanism):
    """Unambiguous profile keys for ONE parent under `mechanism`. A fresh set."""
    return set(_PARENT_MECHANISM_KEYS.get((parent_template, mechanism), ()))


def parent_bindings_by_mechanism(parent_template, mechanism):
    """Unambiguous bindings for ONE parent under `mechanism`, ordered by profile key.

    A tuple of the ORIGINAL row objects; callers that hand a result to their own caller
    build their own containers from it (see gie_carry_forward_bindings).
    """
    return _PARENT_MECHANISM_BINDINGS.get((parent_template, mechanism), ())


rebuild_binding_indexes()
'''

# Fields carried into the runtime table (curated + generated), in a fixed order.
# min_length/max_length carry the registry string constraints (ACL_FILTER).
FIELDS = ["parent_template", "parent_nvpair", "profile_key", "applicable_interface_type",
          "applicable_mode", "type", "valid_values", "default_template", "reset_wire",
          "mechanism", "min_ndfc_version", "min_length", "max_length", "min_value",
          "max_value", "no_log", "wire_values", "smu_unsupported", "string_compare",
          "inert_when", "dropped_on_policy_change", "cleared_on_change_to", "struct_contract",
          "struct_clear_when", "patch_versions", "disable_unmeasured"]

# `patch_versions` -- the exact caller-declared SMU strings with which this identity is admitted among the approved
# SMUs. The parent template of those SMUs was read with the field; the other approved SMUs are not known to declare
# it, and they may report the same NDFC version, so min_ndfc_version cannot separate them. A numeric ND release at
# or above the floor admits the identity as it admits every row. Absent means every approved patch context. Each
# string must also be one of the engine's GIE_ENABLED_PATCH_VERSIONS (a unit test checks it). The engine applies it
# wherever the patch is checked: explicit contribution, withdrawal of an omitted field and dependency rules.

# `disable_unmeasured` -- an explicit change of this field from a stored non-neutral value to a neutral one
# (its declared default) is refused before any request, because what the controller does with the
# configuration the parent created is not measured for that transition. Boolean True or absent.

# `struct_contract` -- required on a `type: struct_list` row and forbidden on any other: the name of the
# list contract in plugins/module_utils/interface_struct_lists.py that validates, serializes and compares
# the value. STRUCT_CONTRACTS is this generator's own copy of those names; a unit test compares the two.

# `struct_clear_when` -- {nvpair, value}, on a struct_list row only: on this parent an explicit empty list may
# replace a stored non-empty one although the row's contract refuses that, provided every stored record of the
# interface holds `value` in the parent nvPair `nvpair`. The module reads that nvPair from the interface it has
# already fetched and never sends it; an absent or different value keeps the refusal. Declare it only where a full
# clear of the field was measured on the parent with the gate at that value.

# `smu_unsupported` -- this identity has NO counterpart in the installed SMU build. The
# row is KEPT so its history and provenance survive; the engine refuses explicit input for
# it before anything is written, and never falls back to the pre-SMU nvPair name. Omission
# is unaffected: the controller cannot return a key it does not declare, so there is
# nothing to carry forward and no reset to invent.
#
# `wire_values` -- public enum value -> SMU nvPair value, for the exact
# (parent_template, parent_nvpair) it is declared on. The SMU templates renamed three OSPF
# enum VOCABULARIES (no_change -> noChange, point_to_point -> pointToPoint, no_passive ->
# noPassive) without changing their meaning. `valid_values` stays the PUBLIC contract, so a
# playbook keeps writing no_change and an SMU spelling is still rejected on input; this map
# is applied only at the wire boundary, in both directions. Absent means identity.
#
# `reset_wire` -- the nvPair wire STRING that withdraws this binding, for the exact
# (parent_template, parent_nvpair) it is declared on.
#
# PRESENCE is the signal, and that is why it is a separate field rather than a value inside
# `default_template`. The empty string is a legitimate reset (ACL_FILTER), so "no reset is
# established" cannot be spelled as "" and cannot be spelled as null either -- null is a
# plausible wire value somewhere in this registry. A row that omits the key has no established
# reset; a row that carries it has one that was MEASURED against a controller and a device.
#
# It answers only "what do we transmit to withdraw this?". It does NOT say whether a current
# value needs withdrawing -- `default_template` answers that, and the two are deliberately
# independent: a declared template default classifies state, it does not prove reset transport.
#
# Stored already in wire form so the comparison path performs no type inference at reconcile
# time: `_to_nvpair_wire` semantics are applied once, here, by the author of the row.

# `inert_when` -- {nvpair, value}: this binding produces no configuration while the gate nvPair of
# the SAME parent holds `value`, so a stored value under that gate is not a withdrawal target. It is
# declared per row from the template body (the field is neither validated nor rendered with the gate
# off), never inferred from an effect relationship: int_loopback's OSPF tag stays live with OSPF off in
# the default VRF (fabric underlay fallback), which its `unless` marker states. Compiled as the same mapping. The gate
# must be a committed binding of the same parent and `value` its verified reset or declared default.
# Optional markers, each read from the same template body:
#   required: the template requires a non-empty value while the gate is active ("OSPF process tag is
#             required"); an empty value with the gate active is refused before any request.
#   strict:   the template refuses a non-neutral value while the gate is off; the row must have a
#             reset_wire, which an explicit merged disable of the gate sends.
#   clear:    "" only, on a string row without a reset_wire: the value sent when the gate ends off,
#             so stored material (an authentication key) is cleared rather than kept.
#   unless:   {nvpair, values}: the binding stays live while another nvPair of the interface holds one of
#             `values`, even with the gate off. int_loopback renders OSPF in the default VRF of an OSPF
#             underlay whatever its `ospf` flag (INTF_VRF "" or "default"), so its tag and options are inert
#             with OSPF off only outside that VRF. An absent or null value of that nvPair is not inert.

# `dropped_on_policy_change` -- True or absent, COMPUTED per parent, never written in a slice. Every
# binding of a parent listed in POLICY_CHANGE_DROPS_CHILDREN carries it: that parent realizes all its
# configuration in interface-scoped child policies (entity and source = the interface) and its delete()
# removes every such child, so when a reset to the role default replaces the parent with another one the
# stored value leaves with it and needs no withdrawal on the destination (which may not declare it). It is
# never a reset: on the same parent the row's reset_wire still applies, a field the destination also
# registers still uses the destination's verified reset, and the value is never written into the
# destination template. A row that writes a different value is refused, so it cannot drift from its parent.

# `cleared_on_change_to` -- a tuple of destination parents, or absent, COMPUTED per parent from
# POLICY_CHANGE_CLEARS_INLINE plus, for a field measured on its own, POLICY_CHANGE_CLEARS_INLINE_FIELDS; never written in
# a slice. A different mechanism from
# dropped_on_policy_change: the source parent renders its configuration inline (setGeneratedConfig, no child
# policy), and when a reset replaces it with one of these destination parents NDFC computes the new expected
# stanza from the destination and negates every running line the destination does not expect. Only for
# those destinations, never for any other, and only for a field the destination does not declare: the cleanup
# comes from the destination's compliance, not from the source, and a field the destination declares is the
# destination's to classify (its verified reset, or the refusal). It is never a reset, and the value is never
# written into the destination.

# `string_compare` -- how the module compares a WANT and a HAVE value of a `type: string`
# binding, for the exact (parent_template, parent_nvpair) it is declared on. Required on every
# committed string row, forbidden on any other type, so a new string binding cannot ship
# without a decision. The legacy comparator lower-cases every scalar, which is right for some
# strings and drops a real change for others (F1: a case-only change of a key or an ACL name
# compared equal and was never sent):
#   exact            the case is part of the value -- secrets and case-sensitive object names
#                    (ACL, prefix-list, MACsec key-chain/policy). Compared byte for byte.
#   casefold         case-insensitive by semantics (IPv6 address text). Legacy lower-casing.
#   case_irrelevant  numeric or dotted text (area id, VLAN list); lower-casing is a no-op.
#   unverified       the case semantics are NOT established (process tags). The legacy
#                    comparison is kept on purpose and the gap is documented; a decision needs
#                    device evidence, not a guess.
STRING_COMPARE_VALUES = frozenset({"exact", "casefold", "case_irrelevant", "unverified"})

# The registry spells the numeric bounds `min` and `max`; the runtime table spells them
# `min_value` and `max_value`. The rename is deliberate: a substring test for "min" -- the
# obvious way to look for these -- also matches `min_ndfc_version` and `min_length`, which is
# exactly the confusion that let 15 declared bounds sit unenforced without anyone noticing.
REGISTRY_FIELD_ALIASES = {"min_value": "min", "max_value": "max"}

# Mechanisms gie_engine can interpret. Anything else is rejected at compile time rather than
# shipped into the runtime table -- see the fail-open note in compile_rows().
KNOWN_MECHANISMS = {"passthrough", "child_pti"}

# Public profile keys owned by the committed set; see the module docstring for why a row
# outside the set that reuses one of them is rejected instead of skipped.
COMMITTED_PROFILE_KEYS = set(COMMITTED_BINDINGS.values())


# Per-row registry schema, enforced HERE rather than by a separate checker script.
#
# WHY HERE. There were two standalone validator scripts kept outside this
# repository (42 and 454 lines) -- and BOTH had been dead for four lots without
# anyone noticing, for different reasons: the first still expected a flat list and every slice is
# now a mapping with a `bindings:` key, the second required a `sensitive` field that only one
# surviving slice declares. Nothing broke loudly because nothing ran them. A validator you have
# to remember to invoke is a validator that goes stale; this function runs on every regeneration,
# which is the only moment the rows are read at all.
#
# SCOPE. Exactly what the dead checkers enforced per row, no more -- recovering a lost net, not
# widening it. Deliberately NOT re-implemented here because compile_rows already does it above:
# the COMMITTED_BINDINGS allowlist, duplicate keys, profile_key mismatch, unknown mechanism, and
# the complete-set check. Deliberately NOT required: `sensitive` (gone from every slice but
# 0b_21) and `evidence_ref` (0b_15's eleven rows have never carried one; adding it is a separate
# decision about data, not about this gate).
SCHEMA_REQUIRED_FIELDS = (
    "parent_template",
    "parent_nvpair",
    "profile_key",
    "applicable_interface_type",
    "applicable_mode",
    "type",
    "presence_model",
    "emit_when",
    "mechanism",
    "min_ndfc_version",
    # One value in the whole registry: 212 occurrences, all `desired_parent`. The 454-line
    # checker asserted the literal, and a negative test rejected `type_builder`.
    "parent_resolution",
)

SCHEMA_TYPES = frozenset({"boolean", "integer", "string", "enum", "struct_list"})

STRUCT_CONTRACTS = frozenset({"vlan_mapping_entries", "dhcp_servers"})

# Parents whose delete() removes every interface-scoped child policy (PTIWrapper.delete(serial,
# "INTERFACE", INTF_NAME, INTF_NAME)) and whose children are all created with entity and source =
# INTF_NAME, read from the installed template body. Every row of these parents carries
# dropped_on_policy_change. int_trunk_host and int_access_host are NOT listed: they render their
# configuration inline (setGeneratedConfig, no child policy), so a policy change removes no child and the
# cleanup of their lines is not established.
POLICY_CHANGE_DROPS_CHILDREN = {
    # SMU 4.3.1.0175006017 (the supported SMU): int_routed_host body sha256 b5345584...: 74 of 74
    # `createOrUpdate(` calls use entity = source = INTF_NAME, and def delete() is byte-identical to the earlier body. The new
    # children (directional LLDP, dampening variants, CDP, DCI tracking, OSPF retransmit interval) follow the same rule. That
    # makes this declaration hold on 017 by SOURCE ANALYSIS; the reset itself was not measured on 017 (the live run on 017
    # applied an explicit merged change to routed, not a reset). The deletion behaviour is therefore an inference there.
    # Distinct evidence on SMU 011 (int_routed_host body sha256 6d37ea6a..., 63 of 63 by the same count): measured on
    # 12.6.0.267 that after a reset from int_routed_host to int_trunk_host the intent kept no routed key and the switch's
    # policy ids returned to their baseline set.
    "int_routed_host",
}

# Inline-rendered parents (setGeneratedConfig, no interface child policy) whose stored lines NDFC negates when a reset
# replaces them with the listed destination: it renders the destination's stanza and removes every running line that
# stanza does not expect. Each entry names its evidence; a parent or destination not listed keeps the policy-change
# refusal.
POLICY_CHANGE_CLEARS_INLINE = {
    # Measured on 12.6.0.267, NX-OS 10.5(5), one border trunk port (the module's ordinary border-default routed payload,
    # then a port deploy): NDFC generated `no ip port access-group <acl> in`, `no spanning-tree port type network`,
    # `no spanning-tree guard root`, `no flowcontrol receive on` and `no flowcontrol send on`; the running became the
    # routed default and the ACL definition stayed. That measurement is on SMU 011. The int_trunk_host body is byte-identical
    # on SMU 4.3.1.0175006017 (sha256 99dc8f0a... on both), so the declaration holds on 017 by source analysis; it was not
    # measured on 017.
    "int_trunk_host": ("int_routed_host",),
    # Same mechanism by template parity. int_access_host bodies: SMU 011 fa5861c6..., SMU 017 103fc249...; def delete() is
    # identical and the only change is the inline `logging event port link-status` line behind loggingEventPortLinkStatus
    # (default false), so the inline rendering of aclFilter, spanningTreePortType and flowcontrol is unchanged. Access to
    # routed was measured on SMU 011, not on 017. loggingEventPortLinkStatus (registered in slice 0b_37) inherits this
    # declaration: its line is rendered by the same config builder, but its negation on access -> routed is not measured.
    # Its access -> trunk negation is measured and declared separately in POLICY_CHANGE_CLEARS_INLINE_FIELDS.
    "int_access_host": ("int_routed_host",),
}

# Per-field additions to POLICY_CHANGE_CLEARS_INLINE, for a transition measured for one field only. The destination
# is appended to the parent's tuple on that row and on no other. As for the parent declaration, the module uses it only
# when the destination does not declare the field; every other field and destination keeps its refusal.
POLICY_CHANGE_CLEARS_INLINE_FIELDS = {
    # Measured on NDFC 12.6.0.267, SMU 4.3.1.0175006017, NX-OS 10.5(5), one leaf access port: a legacy
    # interface/modify from int_access_host with loggingEventPortLinkStatus "true" to the role default int_trunk_host
    # (which does not declare the nvPair) left the pending `logging event port link-status default`; after one port
    # deploy the running, intent and children equalled the baseline. int_access_host body sha256 103fc249...,
    # int_trunk_host 99dc8f0a....
    ("int_access_host", "loggingEventPortLinkStatus"): ("int_trunk_host",),
}


def computed_cleared_on_change_to(parent_template, parent_nvpair):
    """The parent's inline-clearing destinations followed by the field's own, without repetition; None when empty."""
    out = list(POLICY_CHANGE_CLEARS_INLINE.get(parent_template, ()))
    for dst in POLICY_CHANGE_CLEARS_INLINE_FIELDS.get((parent_template, parent_nvpair), ()):
        if dst not in out:
            out.append(dst)
    return tuple(out) or None


def _check_registry_schema(r, key):
    """Reject a row the registry schema does not describe, naming the row and the reason.

    raise, not assert: `python -O` strips assertions, and the comment on the mechanism gate
    above records that as the explicit reason for the convention in this file.
    """
    missing = [f for f in SCHEMA_REQUIRED_FIELDS if f not in r]
    if missing:
        raise ValueError(
            "binding {0!r} is missing required registry field(s) {1}".format(
                key, sorted(missing)
            )
        )
    if r["presence_model"] != "two_axis":
        raise ValueError(
            "binding {0!r} declares presence_model {1!r}; the registry models every "
            "binding as 'two_axis'".format(key, r["presence_model"])
        )
    if r["emit_when"] != "explicit_only":
        raise ValueError(
            "binding {0!r} declares emit_when {1!r}; the registry emits every binding "
            "'explicit_only', which is what makes omission preserve".format(
                key, r["emit_when"]
            )
        )
    if r["type"] not in SCHEMA_TYPES:
        raise ValueError(
            "binding {0!r} declares type {1!r}; known values are {2}".format(
                key, r["type"], sorted(SCHEMA_TYPES)
            )
        )
    # `reset_wire` is optional, and when present it must be the exact nvPair WIRE STRING.
    #
    # `bool` is rejected explicitly and before the str test, because in Python True is not a
    # str but a YAML author writing `reset_wire: false` means the wire string "false" and
    # would otherwise ship a native bool into a map the controller reads as strings. Making
    # that a loud rejection is cheaper than a payload whose boolean never converges -- the
    # failure `_to_nvpair_wire` exists to prevent.
    # New SMU metadata. Validated here so a bad map cannot reach the runtime table, where the
    # inverse conversion would become ambiguous or silently wrong.
    if "wire_values" in r:
        wv = r["wire_values"]
        if not isinstance(wv, dict) or not wv:
            raise ValueError(
                "binding {0!r} declares wire_values {1!r}; it must be a non-empty mapping "
                "of public value -> SMU nvPair value".format(key, wv)
            )
        valid = r.get("valid_values")
        for public, wire in wv.items():
            if not isinstance(public, str) or not isinstance(wire, str):
                raise ValueError(
                    "binding {0!r} wire_values entry {1!r}->{2!r} must map string to "
                    "string".format(key, public, wire)
                )
            if valid is not None and public not in valid:
                raise ValueError(
                    "binding {0!r} maps public value {1!r}, which is not in its registered "
                    "valid_values {2!r}".format(key, public, list(valid))
                )
        if len(set(wv.values())) != len(wv):
            # The reverse lookup has to be a function; two public values sharing one wire
            # value would make gie_public_value pick arbitrarily.
            raise ValueError(
                "binding {0!r} wire_values are not injective: {1!r}".format(key, wv)
            )
        if valid is not None and set(wv) != set(valid):
            raise ValueError(
                "binding {0!r} declares wire_values for {1!r} but valid_values is {2!r}; "
                "every public choice needs a wire spelling".format(
                    key, sorted(wv), list(valid)
                )
            )
    if r["type"] == "string":
        if r.get("string_compare") not in STRING_COMPARE_VALUES:
            raise ValueError(
                "binding {0!r} is a string binding with string_compare {1!r}; every committed "
                "string binding declares one of {2}".format(
                    key, r.get("string_compare"), sorted(STRING_COMPARE_VALUES)
                )
            )
    elif "string_compare" in r:
        raise ValueError(
            "binding {0!r} declares string_compare on type {1!r}; it applies to string "
            "bindings only".format(key, r["type"])
        )
    if r["type"] == "struct_list":
        if r.get("struct_contract") not in STRUCT_CONTRACTS:
            raise ValueError(
                "binding {0!r} is a struct_list binding with struct_contract {1!r}; known contracts are "
                "{2}".format(key, r.get("struct_contract"), sorted(STRUCT_CONTRACTS))
            )
        scalar = sorted(f for f in ("valid_values", "wire_values", "min_length", "max_length", "min", "max") if f in r)
        if scalar:
            raise ValueError(
                "binding {0!r} declares {1} on a struct_list binding; its contract owns the value "
                "rules".format(key, scalar)
            )
        if "struct_clear_when" in r:
            sc = r["struct_clear_when"]
            if (not isinstance(sc, dict) or set(sc) != {"nvpair", "value"}
                    or not all(isinstance(sc[k], str) for k in ("nvpair", "value"))
                    or sc["nvpair"] in ("", r["parent_nvpair"])):
                raise ValueError(
                    "binding {0!r} declares struct_clear_when {1!r}; it must be a mapping with string keys "
                    "'nvpair' (another nvPair of the parent) and 'value' (its stored wire value)".format(key, sc)
                )
    elif "struct_contract" in r:
        raise ValueError(
            "binding {0!r} declares struct_contract on type {1!r}; it applies to struct_list "
            "bindings only".format(key, r["type"])
        )
    elif "struct_clear_when" in r:
        raise ValueError(
            "binding {0!r} declares struct_clear_when on type {1!r}; it applies to struct_list "
            "bindings only".format(key, r["type"])
        )
    if "patch_versions" in r:
        pv = r["patch_versions"]
        if (not isinstance(pv, (list, tuple)) or not pv or len(set(pv)) != len(pv)
                or not all(isinstance(v, str) and v and all(p.isdigit() for p in v.split(".")) for v in pv)):
            raise ValueError(
                "binding {0!r} declares patch_versions {1!r}; it must be a non-empty list of distinct exact "
                "SMU strings".format(key, pv)
            )
    if "disable_unmeasured" in r and (r["disable_unmeasured"] is not True or "default_template" not in r):
        raise ValueError(
            "binding {0!r} declares disable_unmeasured {1!r}; the marker is the boolean True or absent, on a "
            "row that declares its default_template".format(key, r["disable_unmeasured"])
        )
    if "smu_unsupported" in r and r["smu_unsupported"] is not True:
        raise ValueError(
            "binding {0!r} declares smu_unsupported {1!r}; the marker is the boolean True "
            "or absent".format(key, r["smu_unsupported"])
        )
    if "dropped_on_policy_change" in r and (
            r["dropped_on_policy_change"] is not True or r["parent_template"] not in POLICY_CHANGE_DROPS_CHILDREN):
        raise ValueError(
            "binding {0!r} declares dropped_on_policy_change {1!r}; it is computed from the parent "
            "(POLICY_CHANGE_DROPS_CHILDREN) and a row may only repeat the computed value".format(
                key, r["dropped_on_policy_change"])
        )
    if "cleared_on_change_to" in r and (
            tuple(r["cleared_on_change_to"])
            != computed_cleared_on_change_to(r["parent_template"], r["parent_nvpair"])):
        raise ValueError(
            "binding {0!r} declares cleared_on_change_to {1!r}; it is computed from the parent and field "
            "declarations (POLICY_CHANGE_CLEARS_INLINE, POLICY_CHANGE_CLEARS_INLINE_FIELDS) and a row may only "
            "repeat the computed value".format(key, r["cleared_on_change_to"])
        )
    if "inert_when" in r:
        iw = r["inert_when"]
        if (not isinstance(iw, dict) or not {"nvpair", "value"} <= set(iw)
                or not set(iw) <= {"nvpair", "value", "required", "strict", "clear", "unless"}
                or not all(isinstance(iw[k], str) and not isinstance(iw[k], bool) for k in ("nvpair", "value"))):
            raise ValueError(
                "binding {0!r} declares inert_when {1!r}; it must be a mapping with string keys "
                "'nvpair' and 'value' (the gate nvPair and its wire value), optionally 'required', "
                "'strict', 'clear' and 'unless'".format(key, iw)
            )
        if "unless" in iw:
            un = iw["unless"]
            if (not isinstance(un, dict) or set(un) != {"nvpair", "values"} or not isinstance(un["nvpair"], str)
                    or not un["nvpair"] or un["nvpair"] in (r["parent_nvpair"], iw["nvpair"])
                    or not isinstance(un["values"], (list, tuple)) or not un["values"]
                    or not all(isinstance(v, str) for v in un["values"])
                    or len(set(un["values"])) != len(un["values"])):
                raise ValueError(
                    "binding {0!r} declares inert_when unless {1!r}; it must be a mapping with 'nvpair' (another "
                    "nvPair of the interface, not the binding or its gate) and 'values' (a non-empty list of "
                    "distinct wire strings at which the binding stays live)".format(key, un)
                )
        for flag in ("required", "strict"):
            if flag in iw and not isinstance(iw[flag], bool):
                raise ValueError(
                    "binding {0!r} declares inert_when {1} {2!r}; the marker is a boolean".format(key, flag, iw[flag])
                )
        if iw.get("strict") and "reset_wire" not in r:
            raise ValueError(
                "binding {0!r} declares inert_when strict without a reset_wire; disabling the gate needs a "
                "verified neutral value to send".format(key)
            )
        if "clear" in iw and (iw["clear"] != "" or r.get("type") != "string" or "reset_wire" in r):
            raise ValueError(
                "binding {0!r} declares inert_when clear {1!r}; only an empty clear on a string binding "
                "without a reset_wire is supported".format(key, iw["clear"])
            )
    if "reset_wire" in r:
        v = r["reset_wire"]
        if isinstance(v, bool) or not isinstance(v, str):
            raise ValueError(
                "binding {0!r} declares reset_wire {1!r}; it must be the nvPair wire "
                "STRING (\"false\", \"off\", \"\" ...), never a native "
                "bool/int/null".format(key, v)
            )


def compile_rows(slice_rows):
    out = []
    seen = set()
    for r in slice_rows:
        key = (r.get("parent_template"), r.get("parent_nvpair"))
        if key not in COMMITTED_BINDINGS:
            # Not committed. Reject rather than skip when it claims a committed public key.
            if r.get("profile_key") in COMMITTED_PROFILE_KEYS:
                raise ValueError(
                    "unexpected binding {0!r} claims committed profile_key {1!r}".format(
                        key, r.get("profile_key")
                    )
                )
            continue
        if key in seen:
            raise ValueError("duplicate committed binding {0!r}".format(key))
        if r.get("profile_key") != COMMITTED_BINDINGS[key]:
            raise ValueError(
                "unexpected profile_key for committed binding {0!r}".format(key)
            )
        seen.add(key)
        # A mechanism the engine does not know is FAIL-OPEN, not inert: gie_engine compares
        # `== GIE_MECH_PASSTHROUGH` at four sites (generic arg spec, invalid-parent guard,
        # nvPair wire serialization, carry-forward), so an unknown or missing value silently
        # behaves exactly like child_pti and drops the binding out of the generic route. A typo
        # would ship a key that is transported but unguarded and never wire-serialized.
        #
        # raise, not assert: `python -O` strips assertions, and this is a correctness gate.
        #
        # This only rejects labels the engine cannot interpret. It does NOT catch a VALID
        # `child_pti` placed on a binding that owns no dedicated implementation -- which is the
        # error this table actually hit. That needs a test asserting every child_pti binding has
        # one; see test_gie_routed_bindings.py.
        mech = r.get("mechanism")
        if mech not in KNOWN_MECHANISMS:
            raise ValueError(
                "binding {0!r} declares mechanism {1!r}; known values are {2}".format(
                    key, mech, sorted(KNOWN_MECHANISMS)
                )
            )
        _check_registry_schema(r, key)
        row = {}
        for f in FIELDS:
            src = REGISTRY_FIELD_ALIASES.get(f, f)
            if src in r:
                v = r[src]
                if isinstance(v, list):
                    v = tuple(v)
                if f == "inert_when":
                    # Fixed key order, so the rendered table does not depend on how a slice orders them.
                    v = dict((k, v[k]) for k in ("nvpair", "value", "required", "strict", "clear", "unless") if k in v)
                    if "unless" in v:
                        v["unless"] = {"nvpair": v["unless"]["nvpair"], "values": tuple(v["unless"]["values"])}
                if f == "struct_clear_when":
                    v = {"nvpair": v["nvpair"], "value": v["value"]}
                row[f] = v
        if r["parent_template"] in POLICY_CHANGE_DROPS_CHILDREN:
            row["dropped_on_policy_change"] = True
        cleared = computed_cleared_on_change_to(r["parent_template"], r["parent_nvpair"])
        if cleared:
            row["cleared_on_change_to"] = cleared
        out.append(row)
    if seen != set(COMMITTED_BINDINGS):
        missing = sorted(set(COMMITTED_BINDINGS) - seen)
        raise ValueError("missing committed bindings {0!r}".format(missing))
    by_key = dict(((x["parent_template"], x["parent_nvpair"]), x) for x in out)
    for x in out:
        if "inert_when" not in x:
            continue
        gate = by_key.get((x["parent_template"], x["inert_when"]["nvpair"]))
        if gate is None or gate is x:
            raise ValueError(
                "binding {0!r} declares inert_when on {1!r}, which is not another committed binding "
                "of the same parent".format((x["parent_template"], x["parent_nvpair"]), x["inert_when"]["nvpair"])
            )
        neutral = set()
        if "reset_wire" in gate:
            neutral.add(gate["reset_wire"])
        if "default_template" in gate:
            d = gate["default_template"]
            neutral.add(json.dumps(d) if isinstance(d, bool) else str(d))
        if x["inert_when"]["value"] not in neutral:
            raise ValueError(
                "binding {0!r} declares inert_when value {1!r}; it must be the gate's verified reset or "
                "declared default ({2!r})".format((x["parent_template"], x["parent_nvpair"]), x["inert_when"]["value"],
                                                  sorted(neutral))
            )
        seen_chain, cur = {id(x)}, gate
        while "inert_when" in cur:
            if id(cur) in seen_chain:
                raise ValueError(
                    "binding {0!r} declares an inert_when chain that loops".format((x["parent_template"], x["parent_nvpair"]))
                )
            seen_chain.add(id(cur))
            cur = by_key[(cur["parent_template"], cur["inert_when"]["nvpair"])]
    out.sort(key=lambda x: (x["parent_template"], x["parent_nvpair"]))
    return out


def render(rows):
    prov = hashlib.sha256(json.dumps(rows, sort_keys=True, default=list).encode()).hexdigest()
    lines = [
        "# GENERATED - DO NOT EDIT. Static interface binding table.",
        "# Generator: tools/gie_generate_binding_table.py, from the approved registry YAML.",
        "# Runtime imports this module only; it never reads YAML or NDFC templates.",
        f"# provenance_sha256 = {prov}",
        "",
        "from __future__ import absolute_import, division, print_function",
        "__metaclass__ = type",
        "",
        f'PROVENANCE_SHA256 = "{prov}"',
        "",
        "BINDING_TABLE = (",
    ]
    # One key per line rather than one row per line. A row rendered flat reaches ~350
    # characters, well past the 160-column sanity limit, and the generated file is the one
    # place a human cannot fix it by hand -- it says DO NOT EDIT and a regeneration would undo
    # the fix. Wrapping here keeps the output both compliant and diffable: adding a field to a
    # binding shows up as one added line instead of a rewritten row.
    for row in rows:
        lines.append("    {")
        for k in FIELDS:
            if k in row:
                lines.append("        %r: %r," % (k, row[k]))
        lines.append("    },")
    lines += [
        ")",
        "",
    ]
    lines.extend(RUNTIME_HELPERS.strip("\n").split("\n"))
    return "\n".join(lines) + "\n"


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SLICES_DIR = os.path.join(REPO_ROOT, "tools", "registry", "slices")
DEFAULT_TABLE = os.path.join(REPO_ROOT, "plugins", "module_utils", "gie_binding_table.py")


def slice_paths(directory=DEFAULT_SLICES_DIR):
    """The registry slices of ``directory`` in a stable order: file name, byte-wise (locale independent)."""
    found = sorted(glob.glob(os.path.join(directory, "registry_slice_*.yaml")),
                   key=lambda path: os.path.basename(path).encode("utf-8"))
    if not found:
        raise SystemExit("no registry_slice_*.yaml found in {0}".format(directory))
    return found


def build(paths):
    """(text, rows) compiled from the given slice files. Pure: nothing is written."""
    slice_rows = []
    for p in paths:
        with open(p, encoding="utf-8") as handle:
            doc = yaml.safe_load(handle)
        if isinstance(doc, dict):
            doc = doc.get("bindings", [])
        slice_rows.extend(doc or [])
    rows = compile_rows(slice_rows)
    assert len(rows) == len(COMMITTED_BINDINGS), \
        f"expected {len(COMMITTED_BINDINGS)} committed bindings, compiled {len(rows)}"
    return render(rows), rows


def _write(text, out_path):
    with open(out_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def main(*paths):
    if len(paths) < 2:
        raise SystemExit(__doc__)
    slice_files, out_path = list(paths[:-1]), paths[-1]
    text, rows = build(slice_files)
    _write(text, out_path)
    print(f"compiled {len(rows)} bindings -> {out_path}")
    for r in rows:
        print("  ", r["parent_template"], "::", r["parent_nvpair"], "->", r["mechanism"])


def check(slices_dir=DEFAULT_SLICES_DIR, table=DEFAULT_TABLE):
    """Regenerate in memory from ``slices_dir`` and compare, byte for byte, with the versioned ``table``.

    Returns 0 when identical, 1 when they diverge (with the first differing lines), never writes the table.
    """
    files = slice_paths(slices_dir)
    text, rows = build(files)
    with open(table, "rb") as handle:
        versioned = handle.read()
    generated = text.encode("utf-8")
    if generated == versioned:
        print("OK: {0} bindings from {1} slices reproduce {2} byte for byte (sha256 {3})".format(
            len(rows), len(files), os.path.relpath(table, REPO_ROOT), hashlib.sha256(generated).hexdigest()))
        return 0
    diff = list(difflib.unified_diff(
        versioned.decode("utf-8").splitlines(), text.splitlines(),
        fromfile="versioned " + os.path.relpath(table, REPO_ROOT), tofile="regenerated from sources", lineterm="", n=1))
    print("DIVERGENCE: the registry sources do not reproduce the versioned binding table.", file=sys.stderr)
    print("\n".join(diff[:40]), file=sys.stderr)
    print("Review the source change, then run: python3 tools/gie_generate_binding_table.py --regenerate", file=sys.stderr)
    return 1


def cli(argv):
    if not argv or not argv[0].startswith("--"):
        return main(*argv)
    slices_dir, table, mode = DEFAULT_SLICES_DIR, DEFAULT_TABLE, None
    args = list(argv)
    while args:
        arg = args.pop(0)
        if arg in ("--check", "--regenerate"):
            mode = arg
        elif arg in ("--slices", "--table") and args:
            value = os.path.abspath(args.pop(0))
            slices_dir, table = (value, table) if arg == "--slices" else (slices_dir, value)
        else:
            raise SystemExit(__doc__)
    if mode == "--check":
        return check(slices_dir, table)
    if mode == "--regenerate":
        text, rows = build(slice_paths(slices_dir))
        _write(text, table)
        print("regenerated {0} bindings -> {1}".format(len(rows), os.path.relpath(table, REPO_ROOT)))
        return 0
    raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.exit(cli(sys.argv[1:]))
