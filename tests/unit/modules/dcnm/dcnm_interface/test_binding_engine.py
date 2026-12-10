"""Generic interface engine: registry rows, profile-to-nvPair binding and the thin engine contract."""

from __future__ import absolute_import, division, print_function

__metaclass__ = type

import hashlib
import json
import pytest
import yaml

from unittest import mock
from ansible_collections.cisco.dcnm.plugins.module_utils import gie_binding_table
from ansible_collections.cisco.dcnm.plugins.module_utils import gie_engine
from ansible_collections.cisco.dcnm.plugins.module_utils.gie_binding_table import BINDING_TABLE
from ansible_collections.cisco.dcnm.plugins.module_utils.gie_binding_table import PROVENANCE_SHA256
from ansible_collections.cisco.dcnm.plugins.module_utils.gie_binding_table import registered_profile_keys
from ansible_collections.cisco.dcnm.plugins.module_utils.gie_binding_table import resolve_binding
from ansible_collections.cisco.dcnm.plugins.module_utils.gie_engine import gie_version_supported
from ansible_collections.cisco.dcnm.plugins.module_utils.gie_engine import gie_extend_prof_spec
from ansible_collections.cisco.dcnm.plugins.module_utils.gie_engine import gie_contribute_nvpairs
from ansible_collections.cisco.dcnm.plugins.module_utils.gie_engine import gie_validator_type
from ansible_collections.cisco.dcnm.plugins.module_utils.gie_engine import gie_all_registered_keys
from ansible_collections.cisco.dcnm.plugins.module_utils.gie_engine import gie_guarded_keys
from ansible_collections.cisco.dcnm.plugins.module_utils.gie_engine import gie_invalid_parent_key
from ansible_collections.cisco.dcnm.plugins.module_utils.gie_engine import gie_nvpair_keymap
from ansible_collections.cisco.dcnm.plugins.module_utils.gie_engine import gie_carry_forward_bindings
from ansible_collections.cisco.dcnm.plugins.module_utils.gie_engine import gie_validate_binding_value
from ansible_collections.cisco.dcnm.plugins.module_utils.gie_engine import GieBindingError
from ansible_collections.cisco.dcnm.plugins.module_utils.gie_engine import GIE_ENABLED_PATCH_VERSIONS
from ansible_collections.cisco.dcnm.plugins.modules import dcnm_interface

from .helpers.registry_generator import _as_slice_rows
from .helpers.registry_generator import _load_generator


# ====================================================================================================
# Formerly test_gie_thin_engine.py
# ====================================================================================================
# Binding engine unit tests.
#
# Covers intent survival (profile key -> parent nvPair), explicit-only emission, omission
# semantics, value types, and version fail-closed for a registered key. The OSPF-MD
# unsupported-version path stays with the module's compatibility hook and is covered by
# test_dcnm_intf_ospfmd_have_fetch and test_binding_ospf_loopback_subif.


# Declared explicitly for every positive engine-level fixture below.
PATCH = sorted(GIE_ENABLED_PATCH_VERSIONS)[0]

TRUNK = "int_trunk_host"
ACCESS = "int_access_host"
LOOPBACK = "int_fabric_loopback_11_1"
PC_TRUNK = "int_port_channel_trunk_host"
PC_ACCESS = "int_port_channel_access_host"
PC_DOT1Q = "int_port_channel_dot1q_tunnel_host"
ROUTED = "int_routed_host"
VPC_TRUNK = "int_vpc_trunk_host"
VPC_ACCESS = "int_vpc_access_host"

# Baseline rows. These three and their behaviour must not change.
BASELINE_ROWS = {
    (ACCESS, "flowcontrolReceive", "flowcontrol_receive"),
    (TRUNK, "flowcontrolReceive", "flowcontrol_receive"),
}
# Simple passthrough rows.
PASSTHROUGH_ROWS = {
    (TRUNK, "GUARD_MODE", "guard_mode"),
    (PC_TRUNK, "GUARD_MODE", "guard_mode"),
    (ACCESS, "lldpTransmit", "disable_lldp_transmit"),
    (ACCESS, "lldpReceive", "disable_lldp_receive"),
    (TRUNK, "lldpTransmit", "disable_lldp_transmit"),
    (TRUNK, "lldpReceive", "disable_lldp_receive"),
    (ACCESS, "aclFilter", "acl_filter"),
    (TRUNK, "aclFilter", "acl_filter"),
    (PC_ACCESS, "aclFilter", "acl_filter"),
    (PC_TRUNK, "aclFilter", "acl_filter"),
    (PC_DOT1Q, "aclFilter", "acl_filter"),
}
# The OSPF legacy-key pair. Both rows feed the SAME child (ospf_interface_auth), so both
# are child_pti on the loopback parent.
# FLOWCONTROL_SEND, companion of the receive rows. Only these two parents carry FLOWCONTROL,
# so these two rows plus the receive pair close the field's universe.
FC_SEND_ROWS = {
    (TRUNK, "flowcontrolSend", "flowcontrol_send"),
    (ACCESS, "flowcontrolSend", "flowcontrol_send"),
}
# SPANNING_TREE_PORT_TYPE is NOT independent: the template rejects a non-"no" value while
# PORTTYPE_FAST_ENABLED is true, and true is the default on both sides. That relation is
# deliberately not registered -- the precondition lives in a field the registry does not own.
STP_ROWS = {
    (TRUNK, "spanningTreePortType", "spanning_tree_port_type"),
    (ACCESS, "spanningTreePortType", "spanning_tree_port_type"),
}
# QoS statistics. Neither field emits a CLI line of its own: each is the " no-stats" suffix of
# the service-policy line its dependency produces, so with the dependency unmet the value is
# stored on the controller and is a silent no-op on the device.
QOS_STATS_ROWS = {
    (TRUNK, "qosStatsSuppressed", "disable_qos_stats"),
    (ACCESS, "qosStatsSuppressed", "disable_qos_stats"),
    (TRUNK, "queuingStats", "disable_queuing_stats"),
    (ACCESS, "queuingStats", "disable_queuing_stats"),
}
# The same four fields on the port-channel host parents. Each was originally registered only on
# the parents under test at the time; the port-channel templates declare them too, and an
# unregistered binding does not fail -- the module answers "not supported on this interface",
# which is false.
#
# DISABLE_LLDP is included to MEASURE it, not because it is known to work: on these parents the
# template delegates the value to the member policy instead of emitting the CLI itself. Whether
# it reaches the member is an empirical question, answered by the lab, not by preference.
PC_ROWS = {
    (PC_ACCESS, "lldpTransmit", "disable_lldp_transmit"),
    (PC_ACCESS, "lldpReceive", "disable_lldp_receive"),
    (PC_TRUNK, "lldpTransmit", "disable_lldp_transmit"),
    (PC_TRUNK, "lldpReceive", "disable_lldp_receive"),
    (PC_DOT1Q, "lldpTransmit", "disable_lldp_transmit"),
    (PC_DOT1Q, "lldpReceive", "disable_lldp_receive"),
    (PC_ACCESS, "spanningTreePortType", "spanning_tree_port_type"),
    (PC_TRUNK, "spanningTreePortType", "spanning_tree_port_type"),
    (PC_DOT1Q, "spanningTreePortType", "spanning_tree_port_type"),
    (PC_ACCESS, "qosStatsSuppressed", "disable_qos_stats"),
    (PC_TRUNK, "qosStatsSuppressed", "disable_qos_stats"),
    (PC_DOT1Q, "qosStatsSuppressed", "disable_qos_stats"),
    (PC_ACCESS, "queuingStats", "disable_queuing_stats"),
    (PC_TRUNK, "queuingStats", "disable_queuing_stats"),
    (PC_DOT1Q, "queuingStats", "disable_queuing_stats"),
}

# The two vPC host parents. These are the only vPC parents the module can reach: it builds its
# policy key as <type>_<mode> and pol_types carries just "vpc_trunk" and "vpc_access".
#
# Every one of these delegates -- the vPC parent emits no CLI of its own, it hands the value to
# an intermediate _po_11_1 child and, for DISABLE_LLDP, down to a _po_member_11_1. They are still
# `passthrough`, because that word describes who owns validation, the invalid-parent guard, the
# generic prof_spec, carry-forward and wire-form conversion -- not what the template does next.
# int_port_channel_trunk_host::DISABLE_LLDP set the precedent: it delegates too and is
# passthrough.
#
# Measured before registering: GUARD_MODE=root written into the vpc55 parent's nvPairs produced
# `spanning-tree guard root` on both peers of the pair.
#
# GUARD_MODE appears on trunk only -- int_vpc_access_host does not declare it.
VPC_ROWS = {
    (VPC_TRUNK, "spanningTreePortType", "spanning_tree_port_type"),
    (VPC_ACCESS, "spanningTreePortType", "spanning_tree_port_type"),
    (VPC_TRUNK, "lldpTransmit", "disable_lldp_transmit"),
    (VPC_TRUNK, "lldpReceive", "disable_lldp_receive"),
    (VPC_ACCESS, "lldpTransmit", "disable_lldp_transmit"),
    (VPC_ACCESS, "lldpReceive", "disable_lldp_receive"),
    (VPC_TRUNK, "aclFilter", "acl_filter"),
    (VPC_ACCESS, "aclFilter", "acl_filter"),
    (VPC_TRUNK, "GUARD_MODE", "guard_mode"),
    (VPC_TRUNK, "qosStatsSuppressed", "disable_qos_stats"),
    (VPC_ACCESS, "qosStatsSuppressed", "disable_qos_stats"),
    (VPC_TRUNK, "queuingStats", "disable_queuing_stats"),
    (VPC_ACCESS, "queuingStats", "disable_queuing_stats"),
}

# int_routed_host -- the first non-switchport parent. Reachable as pol_types "eth_routed".
#
# Every one of these ends in a child template; none of them emits CLI from the parent itself:
# interface_lldp_disable, bfd_no_echo_interface, interface_ip_access_group_in_11_1 and, for the
# stats pair, interface_qos_service_policy / interface_queuing_service_policy, where the boolean
# rides as the child's DISABLE_STATS parameter rather than gating its creation. All five were
# confirmed present on the controller before registering -- a missing child returns success and
# silently emits nothing.
#
# ARP_TIMEOUT is declared by this template too and is deliberately absent: int_subif and
# int_vlan declare it as well and all three are reachable, so it goes in as one lot across the
# three parents. The generator enforces that, not a reviewer.
ROUTED_ROWS = {
    (ROUTED, "lldpTransmit", "disable_lldp_transmit"),
    (ROUTED, "lldpReceive", "disable_lldp_receive"),
    (ROUTED, "bfdEcho", "disable_bfd_echo"),
    (ROUTED, "ipv4AclIn", "ipv4_acl_in"),
    (ROUTED, "qosStatsSuppressed", "disable_qos_stats"),
    (ROUTED, "queuingStats", "disable_queuing_stats"),
}

# The OSPF vertical slice on the same parent. Separate set because it is the first feature
# registered here that is gated (IsShow="ENABLE_OSPF==true"), and because OSPF_COST is the
# first integer binding to reach the generic carry-forward -- see
# test_binding_ospf_routed.py.
ROUTED_OSPF_ROWS = {
    (ROUTED, "ospf", "enable_ospf"),
    (ROUTED, "ospfTag", "ospf_tag"),
    (ROUTED, "OSPF_AREA_ID", "ospf_area_id"),
    (ROUTED, "ospfCost", "ospf_cost"),
    (ROUTED, "ospfMtuIgnore", "ospf_mtu_ignore"),
    (ROUTED, "ospfShutdown", "ospf_shutdown"),
    (ROUTED, "ospfHelloInterval", "ospf_hello_interval"),
    (ROUTED, "ospfDeadInterval", "ospf_dead_interval"),
    (ROUTED, "ospfTransmitDelay", "ospf_transmit_delay"),
    (ROUTED, "ospfPriority", "ospf_priority"),
    (ROUTED, "ospfPassiveMode", "ospf_passive_mode"),
    (ROUTED, "ospfNetworkType", "ospf_network_type"),
    (ROUTED, "ospfBfdMode", "ospf_bfd_mode"),
}


# The two parents registered for the OSPF work. Listed separately from ROUTED_OSPF_ROWS because
# they are NOT the same set: int_subif and int_vlan both carry OSPF_RETRANSMIT_INTERVAL, which int_routed_host does not declare at all.
SUBIF_OSPF_ROWS = {
    ("int_subif", "ospf", "enable_ospf"),
    ("int_subif", "OSPF_AREA_ID", "ospf_area_id"),
    ("int_subif", "ospfBfdMode", "ospf_bfd_mode"),
    ("int_subif", "ospfCost", "ospf_cost"),
    ("int_subif", "ospfDeadInterval", "ospf_dead_interval"),
    ("int_subif", "ospfHelloInterval", "ospf_hello_interval"),
    ("int_subif", "ospfMtuIgnore", "ospf_mtu_ignore"),
    ("int_subif", "ospfNetworkType", "ospf_network_type"),
    ("int_subif", "ospfPassiveMode", "ospf_passive_mode"),
    ("int_subif", "ospfPriority", "ospf_priority"),
    ("int_subif", "ospfRetransmitInterval", "ospf_retransmit_interval"),
    ("int_subif", "ospfShutdown", "ospf_shutdown"),
    ("int_subif", "ospfTag", "ospf_tag"),
    ("int_subif", "ospfTransmitDelay", "ospf_transmit_delay"),
}

VLAN_OSPF_ROWS = {
    ("int_vlan", "ospf", "enable_ospf"),
    ("int_vlan", "OSPF_AREA_ID", "ospf_area_id"),
    ("int_vlan", "ospfBfdMode", "ospf_bfd_mode"),
    ("int_vlan", "ospfCost", "ospf_cost"),
    ("int_vlan", "ospfDeadInterval", "ospf_dead_interval"),
    ("int_vlan", "ospfHelloInterval", "ospf_hello_interval"),
    ("int_vlan", "ospfMtuIgnore", "ospf_mtu_ignore"),
    ("int_vlan", "ospfNetworkType", "ospf_network_type"),
    ("int_vlan", "ospfPassiveMode", "ospf_passive_mode"),
    ("int_vlan", "ospfPriority", "ospf_priority"),
    ("int_vlan", "ospfRetransmitInterval", "ospf_retransmit_interval"),
    ("int_vlan", "ospfShutdown", "ospf_shutdown"),
    ("int_vlan", "ospfTag", "ospf_tag"),
    ("int_vlan", "ospfTransmitDelay", "ospf_transmit_delay"),
}


# The authentication lot is one set for three parents, not three sets, because the slice that
# registers it is one slice for three parents. The other OSPF families each get their own set
# above, mirroring their own per-parent slices -- this one is shaped like what it describes.
AUTH_OSPF_ROWS = {
    (parent, nvpair, key)
    for parent in ("int_routed_host", "int_subif", "int_vlan")
    for nvpair, key in (
        ("ospfAuthentication", "enable_ospf_auth"),
        ("OSPF_AUTH_KEY_ID", "ospf_auth_key_id"),
        ("OSPF_AUTH_KEY", "ospf_auth_key"),
        ("ospfAuthenticationKeyType", "ospf_authentication_key_type"),
        ("ospfAuthenticationKey", "ospf_authentication_key"),
    )
}

# EIGRP, slice 0b_22. The same comprehension shape as AUTH_OSPF_ROWS, and for the same reason:
# all thirteen fields are identical on the three overlay parents -- type, default, bounds and
# valid values -- which was measured against the controller's own bodies rather than assumed.
# The OSPF scalars needed one set per parent because those templates genuinely diverge.
EIGRP_ROWS = {
    (parent, nvpair, key)
    for parent in ("int_routed_host", "int_subif", "int_vlan")
    for nvpair, key in (
        ("eigrpProcessTag", "eigrp_process_tag"),
        ("eigrpRouting", "enable_eigrp_routing"),
        ("eigrpIpv6Routing", "enable_eigrp_ipv6_routing"),
        ("eigrpIpv4Passive", "eigrp_ipv4_passive"),
        ("eigrpNoIpv4Passive", "eigrp_no_ipv4_passive"),
        ("eigrpNoIpv6Passive", "eigrp_no_ipv6_passive"),
        ("eigrpShutdown", "enable_eigrp_shutdown"),
        ("eigrpBfd", "enable_eigrp_bfd"),
        ("eigrpBfdDisable", "disable_eigrp_bfd"),
        ("eigrpIpv4DistributeListPrefixList", "eigrp_ipv4_distribute_list_prefix_list"),
        ("eigrpIpv4DistributeListDirection", "eigrp_ipv4_distribute_list_direction"),
        ("eigrpIpv6DistributeListPrefixList", "eigrp_ipv6_distribute_list_prefix_list"),
        ("eigrpIpv6DistributeListDirection", "eigrp_ipv6_distribute_list_direction"),
    )
}

# int_loopback, slice 0b_23 -- the USER loopback (mode 'lo'), not int_fabric_loopback_11_1.
# Its own set, not a comprehension shared with another parent, because this template diverges
# from all three overlay parents: OSPF_ADVERTISE_SUBNET exists nowhere else, OSPF_BFD is a
# boolean here as on int_subif while routed and vlan use the enum OSPF_BFD_MODE, and
# OSPF_PASSIVE_MODE is absent entirely.
LOOPBACK_OSPF_ROWS = {
    ("int_loopback", nvpair, key)
    for nvpair, key in (
        ("ospf", "enable_ospf"),
        ("ospfTag", "ospf_tag"),
        ("OSPF_AREA_ID", "ospf_area_id"),
        ("ospfAdvertiseSubnet", "ospf_advertise_subnet"),
        ("ospfCost", "ospf_cost"),
        ("ospfHelloInterval", "ospf_hello_interval"),
        ("ospfDeadInterval", "ospf_dead_interval"),
        ("ospfRetransmitInterval", "ospf_retransmit_interval"),
        ("ospfTransmitDelay", "ospf_transmit_delay"),
        ("ospfPriority", "ospf_priority"),
        ("ospfMtuIgnore", "ospf_mtu_ignore"),
        ("ospfShutdown", "ospf_shutdown"),
        ("ospfNetworkType", "ospf_network_type"),
        ("ospfBfdMode", "ospf_bfd_mode"),
        # These five stay in scope here while they stay retired on the fabric
        # parent: the retirement was about ownership, and a user loopback is not underlay.
        ("ospfAuthentication", "enable_ospf_auth"),
        ("OSPF_AUTH_KEY_ID", "ospf_auth_key_id"),
        ("OSPF_AUTH_KEY", "ospf_auth_key"),
        ("ospfAuthenticationKeyType", "ospf_authentication_key_type"),
        ("ospfAuthenticationKey", "ospf_authentication_key"),
    )
}

# BFD, committed from slices 0b_4 and 0b_5 with their mechanism corrected to
# passthrough, plus the one new row of 0b_24. int_routed_host declares DISABLE_BFD_ECHO and no
# interval field; int_loopback has no interface BFD at all.
BFD_ROWS = {
    (parent, nvpair, key)
    for parent in ("int_subif", "int_vlan")
    for nvpair, key in (
        ("bfdInterval", "enable_bfd_interval"),
        ("bfdTxInterval", "bfd_tx_interval"),
        ("bfdMinRxInterval", "bfd_min_rx_interval"),
        ("bfdMultiplier", "bfd_multiplier"),
    )
} | {("int_vlan", "bfdEcho", "disable_bfd_echo")}

# EIGHT of the family's thirteen, on int_loopback alone (slice 0b_25). Listed explicitly rather
# than reusing EIGRP_ROWS' comprehension with a fourth parent, because the sets are NOT the same:
# the installed int_loopback declares no ENABLE_EIGRP_IPV6_ROUTING and none of the four
# distribute-list fields. Sharing the comprehension would assert a uniformity the controller does
# not have, and would have pinned five bindings NDFC discards in silence.
LOOPBACK_EIGRP_ROWS = {
    ("int_loopback", nvpair, key)
    for nvpair, key in (
        ("eigrpProcessTag", "eigrp_process_tag"),
        ("eigrpRouting", "enable_eigrp_routing"),
        ("eigrpIpv4Passive", "eigrp_ipv4_passive"),
        ("eigrpNoIpv4Passive", "eigrp_no_ipv4_passive"),
        ("eigrpNoIpv6Passive", "eigrp_no_ipv6_passive"),
        ("eigrpShutdown", "enable_eigrp_shutdown"),
        ("eigrpBfd", "enable_eigrp_bfd"),
        ("eigrpBfdDisable", "disable_eigrp_bfd"),
    )
}


# HSRP on int_vlan, slice 0b_26. Three, and only on this parent: it is the only one of the four
# that declares HSRP at all. Listed explicitly because these three are the first rows that sit on
# top of MODULE-NATIVE fields -- enable_hsrp, hsrp_vip, hsrp_group, preempt and hsrp_priority are
# already in the native SVI arg spec, so the engine's contribution is exactly this set and no
# more. A fourth entry here would mean the engine had taken over a field the module already owns.
HSRP_ROWS = {
    ("int_vlan", nvpair, key)
    for nvpair, key in (
        ("hsrpPriorityForwardingThresholdLower", "hsrp_priority_forwarding_threshold_lower"),
        ("hsrpPriorityForwardingThresholdUpper", "hsrp_priority_forwarding_threshold_upper"),
        ("hsrpPreemptDelayMinimum", "hsrp_preempt_delay_minimum"),
        # Slice 0b_27. Registered and tested offline; the live cycle requires IPv6 addressing
        # support in the native SVI arg spec, not in this table.
        ("HSRP_VIPv6", "hsrp_vipv6"),
        ("HSRP_GROUPv6", "hsrp_groupv6"),
    )
}

# Split redirects + ND suppress-RA, slice 0b_28. Nine: three fields on each overlay parent,
# and int_loopback declares none of them. The fourth field of the group,
# DISABLE_IP_REDIRECTS, is NOT here on purpose -- it is native to the module, and registering
# it would make gie_guarded_keys() (a set of profile_key with no parent) claim the name
# globally, which is exactly how ipv6_addr broke int_subif.
REDIRECTS_ROWS = {
    (parent, nvpair, key)
    for parent in ("int_routed_host", "int_subif", "int_vlan")
    for nvpair, key in (
        ("ipv4Redirects", "disable_ipv4_redirects"),
        ("ipv6Redirects", "disable_ipv6_redirects"),
        ("ipv6NdSuppressRa", "ipv6_nd_suppress_ra"),
    )
}

# Dampening, slice 0b_6, corrected to passthrough: seven rows on int_routed_host, the only
# parent of the four that declares this family. Neither C9300v NX-OS image in the lab
# supports its CLI, as measured through NDFC, so validation covers the controller, not the
# device. The count guards the scope: an eighth row would register an undeclared field.
DAMPENING_ROWS = {
    ("int_routed_host", nvpair, key)
    for nvpair, key in (
        ("dampening", "enable_dampening"),
        ("dampeningHalfLife", "dampening_half_life"),
        ("dampeningReuse", "dampening_reuse"),
        ("dampeningSuppress", "dampening_suppress"),
        ("dampeningMaxSuppress", "dampening_max_suppress"),
        ("dampeningRestart", "dampening_restart"),
        ("dampeningRestartPenalty", "dampening_restart_penalty"),
    )
}


# ARP_TIMEOUT, slice 0b_3: three rows, one per overlay parent; int_loopback does not declare it.
# One field, one child (interface_ip_arp_timeout_11_1 -> `ip arp timeout`), one CLI line,
# with no boolean gate or field dependencies. A fourth row would incorrectly include
# int_loopback, which does not declare ARP_TIMEOUT.
ARP_ROWS = {
    (parent, "arpTimeout", "arp_timeout")
    for parent in ("int_routed_host", "int_subif", "int_vlan")
}


# PIM, slice 0b_31: eight rows; their distribution matters, not just the total. sparse appears
# on four parents, dr_priority on three (loopbacks do not elect a DR), and bfd_instance on
# its only declaring parent. A ninth row would incorrectly add dr_priority to int_loopback
# or bfd_instance to a parent that does not declare it.
PIM_ROWS = (
    {(p, "ENABLE_PIM_SPARSE", "enable_pim_sparse")
     for p in ("int_loopback", "int_routed_host", "int_subif", "int_vlan")}
    | {(p, "PIM_DR_PRIORITY", "pim_dr_priority")
       for p in ("int_routed_host", "int_subif", "int_vlan")}
    | {("int_routed_host", "pimBfdInstance", "enable_pim_bfd_instance")}
)


# IPv6 link-local, slice 0b_32: three overlay parents, excluding int_loopback. The parent
# uses `IPv6_LINK_LOCAL`, with a lowercase v, and translates it to the child's uppercase
# IPV6_LINK_LOCAL. Emitting the child spelling would store a key the parent never reads,
# leaving the device without the intended CLI line.
LINK_LOCAL_ROWS = {
    (parent, "ipv6LinkLocal", "ipv6_link_local")
    for parent in ("int_routed_host", "int_subif", "int_vlan")
}


# MACSEC, slice 0b_33: four rows on int_routed_host, the only parent that declares them.
# A fifth row would register a field on a parent that does not declare it.
MACSEC_ROWS = {
    ("int_routed_host", nvpair, key)
    for nvpair, key in (
        ("macsecInterfacePolicy", "enable_macsec_interface_policy"),
        ("macsecKeyChainName", "macsec_key_chain_name"),
        ("macsecPolicyName", "macsec_policy_name"),
        ("macsecFallbackKeyChainName", "macsec_fallback_key_chain_name"),
    )
}


# Batch 2, slice 0b_34: three unrelated fields on two parents. int_vlan reuses the public
# ipv4_acl_in key already registered for int_routed_host; the other two keys are new.
# The slice records the validation scope for ENABLE_VPC_PEER_LINK.
BATCH2_ROWS = {
    ("int_vlan", "ipv4AclIn", "ipv4_acl_in"),
    ("int_vlan", "privateVlanMapping", "private_vlan_mapping"),
    ("int_port_channel_trunk_host", "ENABLE_VPC_PEER_LINK", "enable_vpc_peer_link"),
}


# The vPC dot1q-tunnel parent: the six keys int_vpc_access_host also
# registers, read from the installed int_vpc_dot1q_tunnel. Registered without a reset.
# The REGISTRY_BINDING rows of the three PVLAN parents.
PVLAN_C1_ROWS = {
    ("int_pvlan_host", "lldpTransmit", "disable_lldp_transmit"),
    ("int_pvlan_host", "lldpReceive", "disable_lldp_receive"),
    ("int_port_channel_pvlan_host", "lldpTransmit", "disable_lldp_transmit"),
    ("int_port_channel_pvlan_host", "lldpReceive", "disable_lldp_receive"),
    ("int_port_channel_pvlan_host", "spanningTreePortType", "spanning_tree_port_type"),
    ("int_port_channel_pvlan_host", "queuingStats", "disable_queuing_stats"),
    ("int_vpc_pvlan_host", "lldpTransmit", "disable_lldp_transmit"),
    ("int_vpc_pvlan_host", "lldpReceive", "disable_lldp_receive"),
    ("int_vpc_pvlan_host", "spanningTreePortType", "spanning_tree_port_type"),
    ("int_vpc_pvlan_host", "queuingStats", "disable_queuing_stats"),
    ("int_vpc_pvlan_host", "aclFilter", "acl_filter"),
}

# SMU 017 routed port-channel PIM BFD, slice 0b_39.
L3PO017_ROWS = {
    ("int_l3_port_channel", "pimBfdInstance", "enable_pim_bfd_instance"),
}

# PIM sparse mode and DR priority on the routed port-channel, slice 0b_41.
L3PO_PIM_ROWS = {
    ("int_l3_port_channel", "ENABLE_PIM_SPARSE", "enable_pim_sparse"),
    ("int_l3_port_channel", "PIM_DR_PRIORITY", "pim_dr_priority"),
}

# EIGRP on the routed port-channel, slice 0b_42: the keys of the other four EIGRP parents.
L3PO_EIGRP_ROWS = {
    ("int_l3_port_channel", nv, key) for parent, nv, key in EIGRP_ROWS if parent == "int_routed_host"
}

# BFD echo, ARP timeout and inbound ACL on the routed port-channel, lot rp1: the int_routed_host keys.
RP1_ROWS = {
    ("int_l3_port_channel", "bfdEcho", "disable_bfd_echo"),
    ("int_l3_port_channel", "arpTimeout", "arp_timeout"),
    ("int_l3_port_channel", "ipv4AclIn", "ipv4_acl_in"),
}

# MACsec on the routed port-channel, lot rp2: the int_routed_host keys.
RP2_ROWS = {
    ("int_l3_port_channel", "macsecInterfacePolicy", "enable_macsec_interface_policy"),
    ("int_l3_port_channel", "macsecKeyChainName", "macsec_key_chain_name"),
    ("int_l3_port_channel", "macsecPolicyName", "macsec_policy_name"),
    ("int_l3_port_channel", "macsecFallbackKeyChainName", "macsec_fallback_key_chain_name"),
}

# IPv6 addressing, link-local, ND suppress-RA and redirects on the routed port-channel, lot rp3.
RP3_ROWS = {
    ("int_l3_port_channel", "IPv6", "ipv6_addr"),
    ("int_l3_port_channel", "IPv6_PREFIX", "ipv6_mask_len"),
    ("int_l3_port_channel", "ipv6LinkLocal", "ipv6_link_local"),
    ("int_l3_port_channel", "ipv6NdSuppressRa", "ipv6_nd_suppress_ra"),
    ("int_l3_port_channel", "DISABLE_IP_REDIRECTS", "disable_ip_redirects"),
    ("int_l3_port_channel", "ipv4Redirects", "disable_ipv4_redirects"),
    ("int_l3_port_channel", "ipv6Redirects", "disable_ipv6_redirects"),
}

# Priority flow control, the Ethernet dot1q-tunnel QoS and queuing policies and the routed port-channel statistics, lot rp4.
RP4_ROWS = {
    ("int_routed_host", "ENABLE_PFC", "enable_pfc"),
    ("int_dot1q_tunnel_host", "ENABLE_PFC", "enable_pfc"),
    ("int_l3_port_channel", "ENABLE_PFC", "enable_pfc"),
    ("int_port_channel_dot1q_tunnel_host", "ENABLE_PFC", "enable_pfc"),
    ("int_vpc_trunk_host", "ENABLE_PFC", "enable_pfc"),
    ("int_vpc_access_host", "ENABLE_PFC", "enable_pfc"),
    ("int_vpc_dot1q_tunnel", "ENABLE_PFC", "enable_pfc"),
    ("int_dot1q_tunnel_host", "ENABLE_QOS", "enable_qos"),
    ("int_dot1q_tunnel_host", "QOS_POLICY", "qos_policy"),
    ("int_dot1q_tunnel_host", "QUEUING_POLICY", "queuing_policy"),
    ("int_l3_port_channel", "qosStatsSuppressed", "disable_qos_stats"),
    ("int_l3_port_channel", "queuingStats", "disable_queuing_stats"),
}

# NetFlow on twelve parents and the sampler on int_vlan, lot rp5.
RP5_ROWS = {
    (parent, nvpair, key) for parent in (
        "int_trunk_host", "int_access_host", "int_routed_host", "int_dot1q_tunnel_host", "int_port_channel_trunk_host",
        "int_port_channel_access_host", "int_l3_port_channel", "int_port_channel_dot1q_tunnel_host",
        "int_vpc_trunk_host", "int_vpc_access_host", "int_vpc_dot1q_tunnel", "int_subif")
    for nvpair, key in (("ENABLE_NETFLOW", "enable_netflow"), ("NETFLOW_MONITOR", "netflow_monitor"),
                        ("NETFLOW_SAMPLER", "netflow_sampler"))
} | {("int_vlan", "NETFLOW_SAMPLER", "netflow_sampler")}

# BFD interval on routed Ethernet, lot smu020_routed_bfd (among the SMUs, admitted with patch_version 4.3.1.0175006020
# only).
SMU020_BFD_ROWS = {
    ("int_routed_host", "bfdInterval", "enable_bfd_interval"),
    ("int_routed_host", "bfdTxInterval", "bfd_tx_interval"),
    ("int_routed_host", "bfdMinRxInterval", "bfd_min_rx_interval"),
    ("int_routed_host", "bfdMultiplier", "bfd_multiplier"),
}

# The routed port-channel OSPF family, slice 0b_40.
L3PO_OSPF_ROWS = {
    ("int_l3_port_channel", "ospf", "enable_ospf"),
    ("int_l3_port_channel", "ospfTag", "ospf_tag"),
    ("int_l3_port_channel", "OSPF_AREA_ID", "ospf_area_id"),
    ("int_l3_port_channel", "ospfAuthentication", "enable_ospf_auth"),
    ("int_l3_port_channel", "OSPF_AUTH_KEY_ID", "ospf_auth_key_id"),
    ("int_l3_port_channel", "OSPF_AUTH_KEY", "ospf_auth_key"),
    ("int_l3_port_channel", "ospfAuthenticationKeyType", "ospf_authentication_key_type"),
    ("int_l3_port_channel", "ospfAuthenticationKey", "ospf_authentication_key"),
    ("int_l3_port_channel", "ospfPassiveMode", "ospf_passive_mode"),
    ("int_l3_port_channel", "ospfCost", "ospf_cost"),
    ("int_l3_port_channel", "ospfMtuIgnore", "ospf_mtu_ignore"),
    ("int_l3_port_channel", "ospfHelloInterval", "ospf_hello_interval"),
    ("int_l3_port_channel", "ospfDeadInterval", "ospf_dead_interval"),
    ("int_l3_port_channel", "ospfShutdown", "ospf_shutdown"),
    ("int_l3_port_channel", "ospfTransmitDelay", "ospf_transmit_delay"),
    ("int_l3_port_channel", "ospfRetransmitInterval", "ospf_retransmit_interval"),
    ("int_l3_port_channel", "ospfPriority", "ospf_priority"),
    ("int_l3_port_channel", "ospfNetworkType", "ospf_network_type"),
    ("int_l3_port_channel", "ospfBfdMode", "ospf_bfd_mode"),
}

# IQ1 (PR725 ingress QoS) adds int_vpc_pvlan_host::qosStatsSuppressed (disable_qos_stats, inferred reset).
IQ1_ROWS = {("int_vpc_pvlan_host", "qosStatsSuppressed", "disable_qos_stats")}

# Lot ps1_pvlan_smu_qos: the PFC, QoS and queuing companions that only the SMU templates declare on the PVLAN port-channel
# and vPC parents (inferred resets: the template defaults the native helper already sent in replaced).
PS1_ROWS = {
    ("int_port_channel_pvlan_host", "QUEUING_POLICY", "queuing_policy"),
    ("int_vpc_pvlan_host", "ENABLE_PFC", "enable_pfc"),
    ("int_vpc_pvlan_host", "ENABLE_QOS", "enable_qos"),
    ("int_vpc_pvlan_host", "QOS_POLICY", "qos_policy"),
    ("int_vpc_pvlan_host", "QUEUING_POLICY", "queuing_policy"),
}

# SMU 017 loopback EIGRP, slice 0b_38.
LOEIGRP017_ROWS = {
    ("int_loopback", "eigrpIpv6Routing", "enable_eigrp_ipv6_routing"),
    ("int_loopback", "eigrpIpv4DistributeListPrefixList", "eigrp_ipv4_distribute_list_prefix_list"),
    ("int_loopback", "eigrpIpv4DistributeListDirection", "eigrp_ipv4_distribute_list_direction"),
    ("int_loopback", "eigrpIpv6DistributeListPrefixList", "eigrp_ipv6_distribute_list_prefix_list"),
    ("int_loopback", "eigrpIpv6DistributeListDirection", "eigrp_ipv6_distribute_list_direction"),
}

# SMU 017 first increment, slice 0b_37.
RS1_ROWS = {("int_port_channel_trunk_host", "linkTransmitResetSkip", "link_transmit_reset_skip")}   # slice rs1

# Existing vPC peer-link parent, slice pl1.
# Existing ToR-uplink vPC parent, slice ul1.
UL1_ROWS = {
    ("int_vpc_uplink_access", "ENABLE_QOS", "enable_qos"),
    ("int_vpc_uplink_access", "QOS_POLICY", "qos_policy"),
    ("int_vpc_uplink_access", "qosStatsSuppressed", "disable_qos_stats"),
    ("int_vpc_uplink_access", "spanningTreePortType", "spanning_tree_port_type"),
    ("int_vpc_uplink_access", "ENABLE_STORM_CONTROL", "enable_storm_control"),
    ("int_vpc_uplink_access", "STORM_CONTROL_ACTION", "storm_control_action"),
    ("int_vpc_uplink_access", "STORM_CONTROL_BCAST_LEVEL_PERCENT", "storm_control_broadcast_level_percent"),
    ("int_vpc_uplink_access", "STORM_CONTROL_MCAST_LEVEL_PERCENT", "storm_control_multicast_level_percent"),
    ("int_vpc_uplink_access", "STORM_CONTROL_UCAST_LEVEL_PERCENT", "storm_control_unicast_level_percent"),
    ("int_vpc_uplink_access", "STORM_CONTROL_BCAST_LEVEL_PPS", "storm_control_broadcast_level_pps"),
    ("int_vpc_uplink_access", "STORM_CONTROL_MCAST_LEVEL_PPS", "storm_control_multicast_level_pps"),
    ("int_vpc_uplink_access", "STORM_CONTROL_UCAST_LEVEL_PPS", "storm_control_unicast_level_pps"),
}

# VLAN mapping, slice vm1: the enable flag and the typed entry list on the three trunk parents.
VM1_ROWS = {
    (parent, nv, key)
    for parent in ("int_trunk_host", "int_port_channel_trunk_host", "int_vpc_trunk_host")
    for nv, key in (("enableVlanMapping", "enable_vlan_mapping"), ("vlanMappingEntries", "vlan_mapping_entries"))
}

# DHCP relay servers, slice dr1: the typed list on the routed Ethernet, routed port-channel and subinterface parents.
DR1_ROWS = {(parent, "dhcpServers", "dhcp_servers") for parent in ("int_routed_host", "int_l3_port_channel", "int_subif")}

PL1_ROWS = {
    ("int_vpc_peer_link_po", "ENABLE_QOS", "enable_qos"),
    ("int_vpc_peer_link_po", "QOS_POLICY", "qos_policy"),
    ("int_vpc_peer_link_po", "qosStatsSuppressed", "disable_qos_stats"),
    ("int_vpc_peer_link_po", "spanningTreePortType", "spanning_tree_port_type"),
}

BATCH017_ROWS = {
    ("int_routed_host", "CDP_ENABLE", "enable_cdp"),
    ("int_routed_host", "evpnMultisiteDciTracking", "enable_evpn_multisite_dci_tracking"),
    ("int_routed_host", "ospfRetransmitInterval", "ospf_retransmit_interval"),
    ("int_access_host", "loggingEventPortLinkStatus", "logging_event_port_link_status"),
    ("int_subif", "pimBfdInstance", "enable_pim_bfd_instance"),
}

VPC_DOT1Q_ROWS = {
    ("int_vpc_dot1q_tunnel", nvpair, key)
    for nvpair, key in (
        ("aclFilter", "acl_filter"),
        ("spanningTreePortType", "spanning_tree_port_type"),
        ("qosStatsSuppressed", "disable_qos_stats"),
        ("queuingStats", "disable_queuing_stats"),
        ("lldpTransmit", "disable_lldp_transmit"),
        ("lldpReceive", "disable_lldp_receive"),
    )
}

# CDP and LLDP on the parents whose native profile did not accept them (lot a4_1_discovery).
A4_DISCOVERY_ROWS = {
    ("int_dot1q_tunnel_host", "lldpTransmit", "disable_lldp_transmit"),
    ("int_dot1q_tunnel_host", "lldpReceive", "disable_lldp_receive"),
    ("int_l3_port_channel", "CDP_ENABLE", "enable_cdp"),
    ("int_l3_port_channel", "lldpTransmit", "disable_lldp_transmit"),
    ("int_l3_port_channel", "lldpReceive", "disable_lldp_receive"),
    ("int_port_channel_dot1q_tunnel_host", "CDP_ENABLE", "enable_cdp"),
}

# Dampening on the routed port-channel (lot a4_2_l3po_dampening), the int_routed_host keys.
A4_DAMPENING_ROWS = {
    ("int_l3_port_channel", nvpair, key)
    for nvpair, key in (
        ("dampening", "enable_dampening"),
        ("dampeningHalfLife", "dampening_half_life"),
        ("dampeningReuse", "dampening_reuse"),
        ("dampeningSuppress", "dampening_suppress"),
        ("dampeningMaxSuppress", "dampening_max_suppress"),
        ("dampeningRestart", "dampening_restart"),
        ("dampeningRestartPenalty", "dampening_restart_penalty"),
    )
}

# LACP on the dot1q-tunnel port-channel (lot a4_3_lacp), the native keys of the other port-channel profiles.
A4_LACP_ROWS = {
    ("int_port_channel_dot1q_tunnel_host", "DISABLE_LACP_SUSPEND", "disable_lacp_suspend_individual"),
    ("int_port_channel_dot1q_tunnel_host", "LACP_PORT_PRIO", "lacp_port_priority"),
    ("int_port_channel_dot1q_tunnel_host", "LACP_RATE", "lacp_rate"),
}

# Spanning-tree and port-protection fields (lot a4_4_stp_protection).
A4_STP_HOSTS = ("int_trunk_host", "int_access_host", "int_dot1q_tunnel_host",
                "int_port_channel_trunk_host", "int_port_channel_access_host", "int_port_channel_dot1q_tunnel_host",
                "int_vpc_trunk_host", "int_vpc_access_host", "int_vpc_dot1q_tunnel")
A4_STP_ROWS = (
    {(p, "BPDUFILTER_ENABLED", "bpdu_filter") for p in A4_STP_HOSTS}
    | {(p, "LINK_TYPE", "spanning_tree_link_type") for p in A4_STP_HOSTS}
    | {(p, "ENABLE_ERRDISABLE_ACL", "enable_errdisable_acl") for p in A4_STP_HOSTS[:3]}
    | {("int_dot1q_tunnel_host", "ENABLE_ORPHAN_PORT", "orphan_port"),
       ("int_port_channel_dot1q_tunnel_host", "ENABLE_ORPHAN_PORT", "orphan_port")}
)

# Link settings (lot a4_5_link_settings).
A4_LINK_ROWS = (
    {(p, "NEGOTIATE_AUTO", "negotiate_auto") for p in A4_STP_HOSTS}
    | {(p, "BANDWIDTH", "bandwidth") for p in A4_STP_HOSTS}
    | {(p, "INHERIT_BW", "inherit_bandwidth") for p in A4_STP_HOSTS}
    | {(p, "DEBOUNCE_TIMER", "debounce_timer") for p in A4_STP_HOSTS[:3]}
    | {(p, "DEBOUNCE_LINKUP_TIMER", "debounce_linkup_timer") for p in A4_STP_HOSTS[:3]}
    | {(p, "PORT_DUPLEX_MODE", "duplex") for p in ("int_port_channel_dot1q_tunnel_host", "int_vpc_trunk_host",
                                                   "int_vpc_access_host", "int_vpc_dot1q_tunnel")}
)


# ---- binding package runtime contract ----
def test_package_provenance_and_size():
    expected_keys = (
        BASELINE_ROWS | PASSTHROUGH_ROWS | FC_SEND_ROWS | STP_ROWS
        | QOS_STATS_ROWS | PC_ROWS | VPC_ROWS | ROUTED_ROWS | ROUTED_OSPF_ROWS
        | SUBIF_OSPF_ROWS | VLAN_OSPF_ROWS | AUTH_OSPF_ROWS | EIGRP_ROWS
        | LOOPBACK_OSPF_ROWS | BFD_ROWS | LOOPBACK_EIGRP_ROWS | HSRP_ROWS
        | REDIRECTS_ROWS | DAMPENING_ROWS | ARP_ROWS | PIM_ROWS | LINK_LOCAL_ROWS
        | MACSEC_ROWS | BATCH2_ROWS | VPC_DOT1Q_ROWS | PVLAN_C1_ROWS | IQ1_ROWS | BATCH017_ROWS | LOEIGRP017_ROWS | L3PO017_ROWS
        | L3PO_OSPF_ROWS | RS1_ROWS | PL1_ROWS | UL1_ROWS | L3PO_PIM_ROWS | L3PO_EIGRP_ROWS
        | A4_DISCOVERY_ROWS | A4_DAMPENING_ROWS | A4_LACP_ROWS | A4_STP_ROWS | A4_LINK_ROWS | VM1_ROWS
        | DR1_ROWS | RP1_ROWS | RP2_ROWS | RP3_ROWS | RP4_ROWS | RP5_ROWS | SMU020_BFD_ROWS | PS1_ROWS
    )
    actual_keys = {
        (b["parent_template"], b["parent_nvpair"], b["profile_key"])
        for b in BINDING_TABLE
    }
    # 234 = 228 + the six int_vpc_dot1q_tunnel rows (VPC_DOT1Q_ROWS); 245 = 234 + the eleven PVLAN_C1_ROWS; 246 = 245 + IQ1_ROWS.
    # 251 + LOEIGRP017_ROWS + L3PO017_ROWS + L3PO_OSPF_ROWS + RS1_ROWS + PL1_ROWS + UL1_ROWS + L3PO_PIM_ROWS
    # + L3PO_EIGRP_ROWS + VM1_ROWS + DR1_ROWS + RP1_ROWS
    assert len(L3PO_EIGRP_ROWS) == 13
    assert len(A4_DISCOVERY_ROWS) == 6
    assert len(A4_DAMPENING_ROWS) == 7
    assert len(A4_LACP_ROWS) == 3
    assert len(A4_STP_ROWS) == 23
    assert len(A4_LINK_ROWS) == 37
    assert len(VM1_ROWS) == 6
    assert len(DR1_ROWS) == 3
    assert len(RP1_ROWS) == 3
    assert len(RP2_ROWS) == 4
    assert len(RP3_ROWS) == 7
    assert len(RP4_ROWS) == 12
    assert len(RP5_ROWS) == 37
    assert len(SMU020_BFD_ROWS) == 4
    assert len(PS1_ROWS) == 5
    # + 76: lots a4_1 to a4_5; + 9: slices vm1, dr1; + 63: lots rp1 to rp5; + 4: lot smu020_routed_bfd; + 5: lot ps1_pvlan_smu_qos
    assert len(BINDING_TABLE) == len(actual_keys) == 465
    assert actual_keys == expected_keys
    # The baseline rows must survive verbatim inside the larger table.
    assert BASELINE_ROWS <= actual_keys
    assert len(PASSTHROUGH_ROWS) == 11
    assert len(FC_SEND_ROWS) == 2
    assert len(STP_ROWS) == 2
    assert len(QOS_STATS_ROWS) == 4
    assert len(PC_ROWS) == 15
    assert len(ROUTED_ROWS) == 6
    assert len(ROUTED_OSPF_ROWS) == 13
    assert len(SUBIF_OSPF_ROWS) == 14
    assert len(VLAN_OSPF_ROWS) == 14
    assert len(AUTH_OSPF_ROWS) == 15   # five fields x three parents
    # EIGHT, and the assertion is the point: the family has thirteen and the installed
    # int_loopback declares only these eight. A thirteen here would mean five bindings NDFC
    # discards in silence while the module reports success.
    assert len(LOOPBACK_EIGRP_ROWS) == 8
    # THREE, and the number is the assertion: the engine adds only what the native arg
    # spec lacks. A four here would mean it had absorbed a module-owned field.
    assert len(HSRP_ROWS) == 5
    # Nine rows: three fields on three parents. Twelve would incorrectly include
    # int_loopback, which declares none of these fields.
    assert len(REDIRECTS_ROWS) == 9
    assert len(DAMPENING_ROWS) == 7
    assert len(ARP_ROWS) == 3
    # 8 = 4 sparse + 3 dr_priority + 1 bfd_instance. The distribution matters more than the total.
    assert len(PIM_ROWS) == 8
    assert len(LINK_LOCAL_ROWS) == 3
    assert len(MACSEC_ROWS) == 4
    assert len(BATCH2_ROWS) == 3
    assert len(VPC_DOT1Q_ROWS) == 6
    assert len(PVLAN_C1_ROWS) == 11
    assert len(IQ1_ROWS) == 1
    expected_provenance = hashlib.sha256(
        json.dumps(BINDING_TABLE, sort_keys=True, default=list).encode()
    ).hexdigest()
    assert PROVENANCE_SHA256 == expected_provenance


def test_compiler_accepts_exact_committed_binding_set():
    generator = _load_generator()
    rows = generator.compile_rows(_as_slice_rows(BINDING_TABLE))
    # + 76: lots a4_1 to a4_5; + 9: slices vm1, dr1; + 63: lots rp1 to rp5; + 4: lot smu020_routed_bfd; + 5: lot ps1_pvlan_smu_qos
    assert len(rows) == 465   # 228 + six int_vpc_dot1q_tunnel rows + eleven PVLAN companion rows + one vPC PVLAN row + 0b_37 to 0b_42, rs1, pl1, ul1, vm1, dr1


def test_compiler_rejects_duplicate_or_missing_binding():
    generator = _load_generator()
    rows = _as_slice_rows(BINDING_TABLE)
    with pytest.raises(ValueError, match="duplicate committed binding"):
        generator.compile_rows(rows + [dict(rows[0])])
    with pytest.raises(ValueError, match="missing committed bindings"):
        generator.compile_rows(rows[:-1])


def test_compiler_renames_the_registry_numeric_bounds():
    """registry `min`/`max` -> table `min_value`/`max_value`, values intact.

    The other compiler tests feed BINDING_TABLE back in, which already carries the renamed
    fields, so none of them exercises the alias. This one starts from the REGISTRY shape.

    The rename is not cosmetic: `min` and `max` are prefixes of `min_ndfc_version` and
    `min_length`, and a substring test for "min" -- the obvious way to go looking for these --
    matches those instead. That is how 15 declared bounds stayed unenforced.
    """
    generator = _load_generator()
    rows = []
    for binding in _as_slice_rows(BINDING_TABLE):
        row = dict(binding)
        if row["parent_nvpair"] == "ospfCost":
            row.pop("min_value", None)
            row.pop("max_value", None)
            row["min"] = 1            # registry spelling
            row["max"] = 65535
        rows.append(row)
    compiled = generator.compile_rows(rows)
    cost = next(r for r in compiled if r["parent_nvpair"] == "ospfCost")
    assert cost["min_value"] == 1
    assert cost["max_value"] == 65535
    assert "min" not in cost and "max" not in cost, "the registry spelling must not leak"


def test_compiler_rejects_an_unknown_mechanism():
    """Fail-open guard.

    gie_engine compares `== GIE_MECH_PASSTHROUGH` at four sites, so an unknown value behaves
    exactly like child_pti: out of the generic arg spec, out of the invalid-parent guard, left
    unserialized, out of carry-forward. A typo would ship a binding that is transported but
    never guarded. It must not compile.
    """
    generator = _load_generator()
    for bad in ("passthru", "inline_passthrough", "", None):
        rows = _as_slice_rows(BINDING_TABLE)
        rows[0]["mechanism"] = bad
        with pytest.raises(ValueError, match="declares mechanism"):
            generator.compile_rows(rows)


def test_compiler_requires_a_string_compare_decision_on_every_string_binding():
    """F1: a string binding cannot ship without saying whether its case is part of the value."""
    generator = _load_generator()
    for bad in (None, "", "lower", "EXACT"):
        rows = _as_slice_rows(BINDING_TABLE)
        row = next(r for r in rows if r["type"] == "string")
        if bad is None:
            row.pop("string_compare")
        else:
            row["string_compare"] = bad
        with pytest.raises(ValueError, match="is a string binding with string_compare"):
            generator.compile_rows(rows)


def test_compiler_rejects_string_compare_on_a_non_string_binding():
    generator = _load_generator()
    rows = _as_slice_rows(BINDING_TABLE)
    next(r for r in rows if r["type"] == "boolean")["string_compare"] = "exact"
    with pytest.raises(ValueError, match="declares string_compare on type"):
        generator.compile_rows(rows)


def test_compiler_rejects_profile_key_mismatch():
    generator = _load_generator()
    rows = _as_slice_rows(BINDING_TABLE)
    rows[0]["profile_key"] = "wrong_key"
    with pytest.raises(ValueError, match="unexpected profile_key"):
        generator.compile_rows(rows)


def test_the_loopback_parent_registers_nothing():
    """The fabric loopback has no registered bindings since the OSPF-auth retirement.

    Its three were the only ones, and they were withdrawn because OSPF authentication there is
    underlay authentication that fabricSettings owns. An empty set is the assertion, not an
    oversight: a binding reappearing on this parent should fail here.
    """
    assert registered_profile_keys(LOOPBACK) == set()


def test_registered_keys_per_parent():
    assert registered_profile_keys(TRUNK) == {
        "flowcontrol_receive", "flowcontrol_send", "spanning_tree_port_type",
        "guard_mode", "disable_lldp_transmit", "disable_lldp_receive", "acl_filter",
        "disable_qos_stats", "disable_queuing_stats",
        "bpdu_filter", "spanning_tree_link_type", "enable_errdisable_acl",   # lot a4_4_stp_protection
        "negotiate_auto", "bandwidth", "inherit_bandwidth", "debounce_timer", "debounce_linkup_timer",   # lot a4_5_link_settings
        "enable_vlan_mapping", "vlan_mapping_entries",   # slice vm1
        "enable_netflow", "netflow_monitor", "netflow_sampler",   # lot rp5
    }
    assert registered_profile_keys(ACCESS) == {
        "flowcontrol_receive", "flowcontrol_send", "spanning_tree_port_type",
        "disable_lldp_transmit", "disable_lldp_receive", "acl_filter",
        "disable_qos_stats", "disable_queuing_stats",
        "logging_event_port_link_status",   # SMU 017, slice 0b_37
        "bpdu_filter", "spanning_tree_link_type", "enable_errdisable_acl",   # lot a4_4_stp_protection
        "negotiate_auto", "bandwidth", "inherit_bandwidth", "debounce_timer", "debounce_linkup_timer",   # lot a4_5_link_settings
        "enable_netflow", "netflow_monitor", "netflow_sampler",   # lot rp5
    }
    assert registered_profile_keys(PC_TRUNK) == {
        "guard_mode", "acl_filter", "disable_lldp_transmit", "disable_lldp_receive",
        "spanning_tree_port_type", "disable_qos_stats", "disable_queuing_stats",
        # Batch 2, slice 0b_34: only this port-channel parent declares the peer-link.
        # The slice records its validation scope.
        "enable_vpc_peer_link",
        # The member default of the trunk port-channel reset-skip, slice rs1.
        "link_transmit_reset_skip",
        # Lot a4_4_stp_protection.
        "bpdu_filter", "spanning_tree_link_type",
        "negotiate_auto", "bandwidth", "inherit_bandwidth",   # lot a4_5_link_settings
        "enable_vlan_mapping", "vlan_mapping_entries",   # slice vm1
        "enable_netflow", "netflow_monitor", "netflow_sampler",   # lot rp5
    }
    assert registered_profile_keys(PC_ACCESS) == {
        "acl_filter", "disable_lldp_transmit", "disable_lldp_receive",
        "spanning_tree_port_type", "disable_qos_stats", "disable_queuing_stats",
        # Lot a4_4_stp_protection.
        "bpdu_filter", "spanning_tree_link_type",
        "negotiate_auto", "bandwidth", "inherit_bandwidth",   # lot a4_5_link_settings
        "enable_netflow", "netflow_monitor", "netflow_sampler",   # lot rp5
    }
    assert registered_profile_keys(PC_DOT1Q) == {
        "acl_filter", "disable_lldp_transmit", "disable_lldp_receive",
        "spanning_tree_port_type", "disable_qos_stats", "disable_queuing_stats",
        # CDP on the members of the dot1q-tunnel port-channel, lot a4_1_discovery.
        "enable_cdp",
        # LACP, lot a4_3_lacp.
        "disable_lacp_suspend_individual", "lacp_port_priority", "lacp_rate",
        # Lot a4_4_stp_protection.
        "bpdu_filter", "spanning_tree_link_type", "orphan_port",
        "negotiate_auto", "bandwidth", "inherit_bandwidth",   # lot a4_5_link_settings
        "duplex",
        "enable_pfc",   # lot rp4; native on the trunk and access port-channels
        "enable_netflow", "netflow_monitor", "netflow_sampler",   # lot rp5
    }
    # GUARD_MODE is NOT registered on access parents.
    assert "guard_mode" not in registered_profile_keys(ACCESS)
    assert "guard_mode" not in registered_profile_keys(PC_ACCESS)


def test_flowcontrol_binding_shape():
    b = resolve_binding(TRUNK, "flowcontrol_receive")
    assert b["parent_nvpair"] == "flowcontrolReceive"
    assert b["mechanism"] == "passthrough"
    assert b["type"] == "enum" and b["valid_values"] == ("on", "off")
    assert b["min_ndfc_version"] == "12.6.0.267"


def test_flowcontrol_public_documentation_is_enum_without_default():
    documentation = yaml.safe_load(dcnm_interface.DOCUMENTATION)
    option = documentation["options"]["config"]["suboptions"]["profile_eth"][
        "suboptions"
    ]["flowcontrol_receive"]
    assert option["type"] == "str"
    assert option["choices"] == ["on", "off"]
    assert "default" not in option


def test_registry_drives_comparator_keymap_and_carry_forward():
    assert gie_nvpair_keymap()["flowcontrolReceive"] == "flowcontrol_receive"
    assert gie_nvpair_keymap()["flowcontrolSend"] == "flowcontrol_send"
    assert gie_nvpair_keymap()["spanningTreePortType"] == "spanning_tree_port_type"
    # FLOWCONTROL_SEND is passthrough, so it DOES join the carry-forward set -- the opposite
    # of the OSPF bindings, which are child_pti and are excluded. That difference is what
    # makes omitting the key preserve the controller's value instead of being a silent no-op.
    assert {
        (r["parent_nvpair"], r["profile_key"]) for r in gie_carry_forward_bindings(TRUNK)
    } == {
        ("flowcontrolReceive", "flowcontrol_receive"),
        ("flowcontrolSend", "flowcontrol_send"),
        ("spanningTreePortType", "spanning_tree_port_type"),
        ("GUARD_MODE", "guard_mode"),
        ("lldpTransmit", "disable_lldp_transmit"),
        ("lldpReceive", "disable_lldp_receive"),
        ("aclFilter", "acl_filter"),
        ("qosStatsSuppressed", "disable_qos_stats"),
        ("queuingStats", "disable_queuing_stats"),
        # Lot a4_4_stp_protection.
        ("BPDUFILTER_ENABLED", "bpdu_filter"),
        ("LINK_TYPE", "spanning_tree_link_type"),
        ("ENABLE_ERRDISABLE_ACL", "enable_errdisable_acl"),
        # Lot a4_5_link_settings.
        ("NEGOTIATE_AUTO", "negotiate_auto"),
        ("BANDWIDTH", "bandwidth"),
        ("INHERIT_BW", "inherit_bandwidth"),
        ("DEBOUNCE_TIMER", "debounce_timer"),
        ("DEBOUNCE_LINKUP_TIMER", "debounce_linkup_timer"),
        ("enableVlanMapping", "enable_vlan_mapping"),     # slice vm1
        ("vlanMappingEntries", "vlan_mapping_entries"),
        # Lot rp5: NetFlow, pinned in test_binding_netflow.py.
        ("ENABLE_NETFLOW", "enable_netflow"),
        ("NETFLOW_MONITOR", "netflow_monitor"),
        ("NETFLOW_SAMPLER", "netflow_sampler"),
    }
    assert {
        (r["parent_nvpair"], r["profile_key"]) for r in gie_carry_forward_bindings(ACCESS)
    } == {
        ("flowcontrolReceive", "flowcontrol_receive"),
        ("flowcontrolSend", "flowcontrol_send"),
        ("spanningTreePortType", "spanning_tree_port_type"),
        ("lldpTransmit", "disable_lldp_transmit"),
        ("lldpReceive", "disable_lldp_receive"),
        ("aclFilter", "acl_filter"),
        ("qosStatsSuppressed", "disable_qos_stats"),
        ("queuingStats", "disable_queuing_stats"),
        ("loggingEventPortLinkStatus", "logging_event_port_link_status"),   # SMU 017, slice 0b_37
        # Lot a4_4_stp_protection.
        ("BPDUFILTER_ENABLED", "bpdu_filter"),
        ("LINK_TYPE", "spanning_tree_link_type"),
        ("ENABLE_ERRDISABLE_ACL", "enable_errdisable_acl"),
        # Lot a4_5_link_settings.
        ("NEGOTIATE_AUTO", "negotiate_auto"),
        ("BANDWIDTH", "bandwidth"),
        ("INHERIT_BW", "inherit_bandwidth"),
        ("DEBOUNCE_TIMER", "debounce_timer"),
        ("DEBOUNCE_LINKUP_TIMER", "debounce_linkup_timer"),
        # Lot rp5: NetFlow, pinned in test_binding_netflow.py.
        ("ENABLE_NETFLOW", "enable_netflow"),
        ("NETFLOW_MONITOR", "netflow_monitor"),
        ("NETFLOW_SAMPLER", "netflow_sampler"),
    }
    assert gie_carry_forward_bindings(LOOPBACK) == []


def test_ambiguous_registry_nvpair_keymap_fails_closed(monkeypatch):
    conflicting = dict(BINDING_TABLE[0])
    conflicting["profile_key"] = "different_public_key"
    monkeypatch.setattr(
        gie_engine, "BINDING_TABLE", BINDING_TABLE + (conflicting,)
    )
    with pytest.raises(GieBindingError, match="ambiguous registered nvPair"):
        gie_nvpair_keymap()


@pytest.mark.parametrize("value", [True, "bogus", 1, None])
def test_binding_value_rejects_malformed_native_have(value):
    with pytest.raises(GieBindingError, match="authoritative controller value"):
        gie_validate_binding_value(
            TRUNK, "flowcontrol_receive", value, value_source="have"
        )


@pytest.mark.parametrize("value", ["on", "off"])
def test_binding_value_accepts_exact_native_enum(value):
    assert gie_validate_binding_value(TRUNK, "flowcontrol_receive", value) == value


# ---- FLOWCONTROL transport: intent survival + omission + native type ----

@pytest.mark.parametrize("val", ["on", "off"])
def test_flowcontrol_explicit_contributes_native_string(val):
    add, err = gie_contribute_nvpairs(
        TRUNK, {"mode": "trunk", "flowcontrol_receive": val}, "12.6.0.267", PATCH
    )
    assert err is None
    assert add == {"flowcontrolReceive": val}
    assert isinstance(add["flowcontrolReceive"], str)


def test_flowcontrol_omitted_contributes_nothing():
    add, err = gie_contribute_nvpairs(ACCESS, {"mode": "access", "description": "x"}, "12.6.0.267")
    assert err is None and add == {}


def test_flowcontrol_present_on_both_parents():
    for p, m in [(TRUNK, "trunk"), (ACCESS, "access")]:
        add, err = gie_contribute_nvpairs(
            p, {"mode": m, "flowcontrol_receive": "on"}, "12.6.0.267", PATCH
        )
        assert err is None and add == {"flowcontrolReceive": "on"}


# ---- version fail-closed for a registered explicit key (FLOWCONTROL normal rule) ----

@pytest.mark.parametrize("ver", ["12.6.0.266", "12.5.9.999", None, "", "bogus", "12.x.0.1"])
def test_flowcontrol_below_or_bad_version_fails_closed(ver):
    add, err = gie_contribute_nvpairs(TRUNK, {"flowcontrol_receive": "on"}, ver)
    assert add is None and err is not None


@pytest.mark.parametrize("ver", ["12.6.0.267", "12.6.0.300", "12.7.0.1", "13.0.0.0"])
def test_flowcontrol_at_or_above_floor_ok(ver):
    add, err = gie_contribute_nvpairs(TRUNK, {"flowcontrol_receive": "off"}, ver, PATCH)
    assert err is None and add == {"flowcontrolReceive": "off"}


def test_version_supported_matches_semantics():
    assert gie_version_supported("12.6.0.267", "12.6.0.267") is True
    assert gie_version_supported("12.6.0.266", "12.6.0.267") is False
    assert gie_version_supported(None, "12.6.0.267") is False
    assert gie_version_supported("garbage", "12.6.0.267") is False


# ---- spec extension: explicit-only, no default ----

def test_extend_spec_adds_only_present_key_with_choices_no_default():
    spec = {"mode": {"type": "str"}}
    gie_extend_prof_spec(spec, TRUNK, {"mode": "trunk", "flowcontrol_receive": "on"})
    assert "flowcontrol_receive" in spec
    assert spec["flowcontrol_receive"]["choices"] == ["on", "off"]
    assert "default" not in spec["flowcontrol_receive"]


def test_extend_spec_skips_omitted_key():
    spec = {"mode": {"type": "str"}}
    gie_extend_prof_spec(spec, TRUNK, {"mode": "trunk"})
    assert "flowcontrol_receive" not in spec


# ---- B1: engine OWNS OSPF-MD binding resolution + supported-version transport (child_pti) ----

@pytest.mark.parametrize("val", [True, False])
@pytest.mark.parametrize("ver", ["12.6.0.266", None, "", "bogus"])
def test_ospfmd_withheld_not_failed_on_unsupported_version(val, ver):
    # child_pti: on an unsupported/unknown/malformed version the engine WITHHOLDS (no error),
    # so the module's capability gate + HAVE reconcile (compat hook) owns that path.
    add, err = gie_contribute_nvpairs(LOOPBACK, {"enable_ospf_auth_message_digest": val}, ver)
    assert err is None and add == {}


def test_ospfmd_not_in_generic_eth_spec_extension():
    # OSPF-MD (child_pti) is transported via contribute, but is NOT part of the GENERIC eth spec
    # extension (it keeps its dedicated native-boolean validate). No feature branch either way.
    spec = {}
    gie_extend_prof_spec(spec, LOOPBACK, {"enable_ospf_auth_message_digest": True})
    assert "enable_ospf_auth_message_digest" not in spec


def test_every_binding_uses_the_version_gate_with_no_exceptions():
    """Renamed from ...uses_passthrough_not_child_pti.

    It used to contrast FLOWCONTROL against the one child_pti binding, which had a withhold
    carve-out on an unsupported version. That binding is retired, so there is nothing left to
    contrast against -- and the assertion worth keeping is the stronger one: NO binding has a
    carve-out now, so an explicit value on an unsupported version fails closed, always.
    """
    assert resolve_binding(TRUNK, "flowcontrol_receive")["mechanism"] == "passthrough"
    assert all(b["mechanism"] == "passthrough" for b in BINDING_TABLE), (
        "a non-passthrough binding reappeared; the version-gate rule is no longer universal"
    )


def test_non_ospf_child_pti_does_not_inherit_ospf_withhold(monkeypatch):
    synthetic = {
        "parent_template": "synthetic_parent",
        "parent_nvpair": "ENABLE_SYNTHETIC_CHILD",
        "profile_key": "enable_synthetic_child",
        "applicable_interface_type": "svi",
        "applicable_mode": "vlan",
        "type": "boolean",
        "default_template": False,
        "mechanism": "child_pti",
        "min_ndfc_version": "12.6.0.267",
    }
    monkeypatch.setattr(
        gie_binding_table,
        "BINDING_TABLE",
        gie_binding_table.BINDING_TABLE + (synthetic,),
    )
    # The table indexes the packaged registry once, at import, and deliberately does not
    # watch for a replaced global -- see rebuild_binding_indexes(). Without this call the
    # synthetic parent stays invisible to every lookup and the test passes for the wrong
    # reason: contribute would answer ({}, None) for an unknown parent instead of
    # exercising the version gate on the synthetic row. Teardown rebuilds from the
    # restored global so no later test in this process inherits these indexes.
    gie_binding_table.rebuild_binding_indexes()
    try:
        add, err = gie_contribute_nvpairs(
            "synthetic_parent", {"enable_synthetic_child": True}, "12.6.0.266"
        )
    finally:
        monkeypatch.undo()
        gie_binding_table.rebuild_binding_indexes()
    assert add is None
    assert err is not None


# ---- B4: validator type comes from binding metadata; unknown fails closed ----

def test_validator_type_mapping_known():
    assert gie_validator_type("boolean") == "bool"
    assert gie_validator_type("enum") == "str"
    assert gie_validator_type("string") == "str"
    assert gie_validator_type("integer") == "int"


@pytest.mark.parametrize("bad", ["nonsense", "", None, "list", "dict"])
def test_validator_type_unknown_fails_closed(bad):
    with pytest.raises(GieBindingError):
        gie_validator_type(bad)


def test_extend_spec_flowcontrol_enum_maps_to_str():
    spec = {}
    gie_extend_prof_spec(spec, TRUNK, {"flowcontrol_receive": "on"})
    assert spec["flowcontrol_receive"]["type"] == "str"


def test_contribute_preserves_native_types_no_stringification():
    # enum -> native str; boolean -> native bool (not the "True"/"true" string)
    a1, err1 = gie_contribute_nvpairs(TRUNK, {"flowcontrol_receive": "on"}, "12.6.0.267", PATCH)
    assert a1["flowcontrolReceive"] == "on" and isinstance(a1["flowcontrolReceive"], str)
    # The native-value case used to be the loopback child_pti binding, the only mechanism that
    # left a value unserialized. With child_pti retired every binding is passthrough, so the
    # wire form is now universal -- which is the property worth asserting.
    a2, err2 = gie_contribute_nvpairs(ROUTED, {"enable_ospf": True}, "12.6.0.267", PATCH)
    assert a2["ospf"] == "true" and isinstance(a2["ospf"], str)


# ---- B2: registry-known key on an invalid desired parent -> fail closed (engine helper) ----

def test_all_registered_and_guarded_keys():
    assert gie_all_registered_keys() == {
        "flowcontrol_receive", "flowcontrol_send", "spanning_tree_port_type",
        "guard_mode", "disable_lldp_transmit", "disable_lldp_receive", "acl_filter",
        "disable_qos_stats", "disable_queuing_stats",
        # Lot a4_5_link_settings; duplex is native on the other profiles.
        "negotiate_auto", "duplex", "bandwidth", "inherit_bandwidth", "debounce_timer", "debounce_linkup_timer",
        "link_transmit_reset_skip",
        # Lot a4_4_stp_protection; orphan_port is native on the trunk and access profiles.
        "bpdu_filter", "spanning_tree_link_type", "enable_errdisable_acl", "orphan_port",
        # LACP on the dot1q-tunnel port-channel, lot a4_3_lacp (native on the other port-channel and vPC profiles).
        "disable_lacp_suspend_individual", "lacp_port_priority", "lacp_rate",
        "disable_bfd_echo", "ipv4_acl_in",
        # OSPF, slices 0b_18/0b_19/0b_20. SIXTEEN distinct names across the three overlay
        # parents plus int_loopback. Written as one list on purpose: the earlier version listed
        # each lot separately, and because the lots SHARE names the set silently collapsed them
        # -- thirteen redundant entries that made the literal look bigger than what it asserts.
        # That sharing is the design (bindings are keyed by (parent, nvpair), not by name), so
        # the place to see it is the table, not this set.
        "enable_ospf", "ospf_tag", "ospf_area_id", "ospf_cost", "ospf_mtu_ignore",
        "ospf_shutdown", "ospf_hello_interval", "ospf_dead_interval", "ospf_transmit_delay",
        "ospf_priority", "ospf_passive_mode", "ospf_network_type", "ospf_bfd_mode",
        # Only from the second lot (int_subif / int_vlan). ospf_bfd and ospf_passive_interface are input aliases since SMU 017.
        "ospf_retransmit_interval",
        # The authentication lot, on all three OSPF parents. Passthrough like the rest, so
        # the generic guard owns it too: a key on the wrong parent is refused by the engine,
        # not by a validator written for this family.
        "enable_ospf_auth", "ospf_auth_key_id", "ospf_auth_key",
        "ospf_authentication_key_type", "ospf_authentication_key",
        # EIGRP, slice 0b_22. Thirteen fields, identical on int_routed_host, int_subif and
        # int_vlan -- measured against the bodies the controller runs, not the batch on disk.
        # EIGRP_PROCESS_TAG gates the other twelve, and the TEMPLATE refuses the tagless
        # case itself ("EIGRP process tag is required when EIGRP interface options are
        # enabled", int_routed_host:897). The engine transports and does not duplicate it.
        "eigrp_process_tag", "enable_eigrp_routing", "enable_eigrp_ipv6_routing",
        "eigrp_ipv4_passive", "eigrp_no_ipv4_passive", "eigrp_no_ipv6_passive",
        "enable_eigrp_shutdown", "enable_eigrp_bfd", "disable_eigrp_bfd",
        "eigrp_ipv4_distribute_list_prefix_list", "eigrp_ipv4_distribute_list_direction",
        "eigrp_ipv6_distribute_list_prefix_list", "eigrp_ipv6_distribute_list_direction",
        # int_loopback, slice 0b_23. Only ONE public key is new -- the other eighteen are names
        # this table already carries on other parents, which is the point of keying bindings by
        # (parent, nvpair) rather than by name.
        # HSRP on int_vlan, slice 0b_26. Three new public keys, and the only lot whose fields
        # sit on top of MODULE-NATIVE ones: enable_hsrp, hsrp_vip, hsrp_group, preempt and
        # hsrp_priority are already in the native SVI arg spec, so the engine adds only these.
        # The template enforces the whole dependency chain, including `lower cannot exceed
        # upper` -- a relationship between two fields that the registry cannot express.
        "hsrp_priority_forwarding_threshold_lower",
        "hsrp_priority_forwarding_threshold_upper",
        "hsrp_preempt_delay_minimum",
        # HSRP IPv6, slice 0b_27: two keys. HSRP_VIPv6 is the first template address field
        # in the table (ipV6Address -> string; NDFC validates the format).
        # IPv6/PREFIXv6 were removed: registering ipv6_addr made the guard reject it on
        # int_subif, where the native spec already supports it. See the slice.
        "hsrp_vipv6",
        "hsrp_groupv6",
        # Split redirects + ND suppress-RA, slice 0b_28: three public keys on each of the
        # three overlay parents. DISABLE_IP_REDIRECTS is native and stays out; registering
        # it would repeat the ipv6_addr defect because gie_guarded_keys() is not parent-scoped.
        "disable_ipv4_redirects",
        "disable_ipv6_redirects",
        "ipv6_nd_suppress_ra",
        # Dampening, slice 0b_6, corrected from child_pti to passthrough: seven keys on
        # int_routed_host only. Neither tested C9300v NX-OS image supports its CLI,
        # so these bindings have controller validation, not device validation.
        "enable_dampening", "dampening_half_life", "dampening_reuse", "dampening_suppress",
        "dampening_max_suppress", "dampening_restart", "dampening_restart_penalty",
        # ARP_TIMEOUT, slice 0b_3, registered: one public key on three
        # overlay parents; int_loopback does not declare it. One field, one child,
        # one CLI line, with no gate or dependencies. See phase41.
        "arp_timeout",
        # PIM, slice 0b_31: three public keys across eight rows, distributed unevenly:
        # sparse on four parents, dr_priority on three (loopbacks do not elect a DR),
        # and bfd_instance on int_routed_host only. See phase42.
        "enable_pim_sparse", "pim_dr_priority", "enable_pim_bfd_instance",
        # IPv6 link-local, slice 0b_32: one public key on three overlay parents,
        # excluding int_loopback. The parent nvPair is `IPv6_LINK_LOCAL`, with a lowercase
        # v; the parent translates it to the uppercase name expected by the child.
        "ipv6_link_local",
        # MACSEC, slice 0b_33: four public keys on int_routed_host, the only parent that
        # declares them. The enable flag and object names (keychain and policy references)
        # are not secrets, hence no_log false. See phase44.
        "enable_macsec_interface_policy", "macsec_key_chain_name", "macsec_policy_name",
        "macsec_fallback_key_chain_name",
        # Batch 2, slice 0b_34: three unrelated fields on two parents. int_vlan reuses
        # ipv4_acl_in from int_routed_host, demonstrating why bindings are keyed by
        # (parent, nvpair). The other two public keys are new.
        "private_vlan_mapping", "enable_vpc_peer_link",
        "ospf_advertise_subnet",
        # BFD, slice 0b_24 and the eight rows of 0b_4/0b_5 committed with their mechanism
        # corrected from child_pti to passthrough. Four public keys; disable_bfd_echo was
        # already here, from int_routed_host.
        "enable_bfd_interval", "bfd_tx_interval", "bfd_min_rx_interval", "bfd_multiplier",
        # SMU 017 first increment, slice 0b_37: three new public keys. enable_cdp is registered on
        # int_routed_host and native elsewhere (GIE_NATIVE_ELSEWHERE_KEYS).
        "enable_cdp", "enable_evpn_multisite_dci_tracking", "logging_event_port_link_status",
        # Slice pl1: the peer-link QoS keys, registered on int_vpc_peer_link_po and native elsewhere.
        "enable_qos", "qos_policy",
        # Slice ul1: the ToR-uplink storm-control keys, registered on int_vpc_uplink_access and native elsewhere.
        "enable_storm_control", "storm_control_action",
        "storm_control_broadcast_level_percent", "storm_control_multicast_level_percent",
        "storm_control_unicast_level_percent", "storm_control_broadcast_level_pps",
        "storm_control_multicast_level_pps", "storm_control_unicast_level_pps",
        # Slice vm1: VLAN mapping on the three trunk parents; the entries are a typed list.
        "enable_vlan_mapping", "vlan_mapping_entries",
        # Slice dr1: the DHCP relay server list on the routed, routed port-channel and subinterface parents.
        "dhcp_servers",
        # Lot rp3: the routed port-channel IPv6 pair and combined redirect option, native elsewhere.
        "ipv6_addr", "ipv6_mask_len", "disable_ip_redirects",
        # Lot rp4: priority flow control and the queuing policy, native elsewhere.
        "enable_pfc", "queuing_policy",
        # Lot rp5: NetFlow; enable_netflow and netflow_monitor are native elsewhere.
        "enable_netflow", "netflow_monitor", "netflow_sampler",
    }
    # only passthrough keys are generically guarded; child_pti (OSPF-MD) keeps its own validate.
    # flowcontrol_send joins this set precisely BECAUSE it is passthrough -- the engine owns
    # its invalid-parent guard, unlike the OSPF bindings below.
    assert gie_guarded_keys() == {
        "flowcontrol_receive", "flowcontrol_send", "spanning_tree_port_type",
        "disable_bfd_echo", "ipv4_acl_in",
        "guard_mode", "disable_lldp_transmit", "disable_lldp_receive", "acl_filter",
        "disable_qos_stats", "disable_queuing_stats",
        # Lot a4_4_stp_protection: new public keys, guarded; orphan_port is native elsewhere and is not.
        "bpdu_filter", "spanning_tree_link_type", "enable_errdisable_acl",
        # Lot a4_5_link_settings: new public keys, guarded; duplex is native elsewhere and is not.
        "negotiate_auto", "bandwidth", "inherit_bandwidth", "debounce_timer", "debounce_linkup_timer",
        "link_transmit_reset_skip",
        # The routed OSPF slice is passthrough, so the generic guard owns it -- unlike the
        # fabric-loopback OSPF-MD trio asserted out of this set just below. Delegating to a
        # child template inside NDFC does not change which side of this line a binding sits on.
        # Same sixteen as the set above, and for the same reason written once: the two lots
        # share most of their names and a set literal that repeats them asserts less than it
        # appears to.
        "enable_ospf", "ospf_tag", "ospf_area_id", "ospf_cost", "ospf_mtu_ignore",
        "ospf_shutdown", "ospf_hello_interval", "ospf_dead_interval", "ospf_transmit_delay",
        "ospf_priority", "ospf_passive_mode", "ospf_network_type", "ospf_bfd_mode",
        "ospf_retransmit_interval",
        # The authentication lot, on all three OSPF parents. Passthrough like the rest, so
        # the generic guard owns it too: a key on the wrong parent is refused by the engine,
        # not by a validator written for this family.
        "enable_ospf_auth", "ospf_auth_key_id", "ospf_auth_key",
        "ospf_authentication_key_type", "ospf_authentication_key",
        # EIGRP, slice 0b_22. Passthrough like the OSPF rows, so the generic guard owns the
        # wrong-parent case for all thirteen. Nothing here enforces the EIGRP_PROCESS_TAG gate:
        # NDFC already rejects an EIGRP option with no effective tag, and a module-side rule
        # demanding the tag in every profile would break a valid partial update whose tag comes
        # from HAVE.
        "eigrp_process_tag", "enable_eigrp_routing", "enable_eigrp_ipv6_routing",
        "eigrp_ipv4_passive", "eigrp_no_ipv4_passive", "eigrp_no_ipv6_passive",
        "enable_eigrp_shutdown", "enable_eigrp_bfd", "disable_eigrp_bfd",
        "eigrp_ipv4_distribute_list_prefix_list", "eigrp_ipv4_distribute_list_direction",
        "eigrp_ipv6_distribute_list_prefix_list", "eigrp_ipv6_distribute_list_direction",
        # int_loopback, slice 0b_23. Only ONE public key is new -- the other eighteen are names
        # this table already carries on other parents, which is the point of keying bindings by
        # (parent, nvpair) rather than by name.
        # HSRP on int_vlan, slice 0b_26. Three new public keys, and the only lot whose fields
        # sit on top of MODULE-NATIVE ones: enable_hsrp, hsrp_vip, hsrp_group, preempt and
        # hsrp_priority are already in the native SVI arg spec, so the engine adds only these.
        # The template enforces the whole dependency chain, including `lower cannot exceed
        # upper` -- a relationship between two fields that the registry cannot express.
        "hsrp_priority_forwarding_threshold_lower",
        "hsrp_priority_forwarding_threshold_upper",
        "hsrp_preempt_delay_minimum",
        # HSRP IPv6, slice 0b_27: two keys. HSRP_VIPv6 is the first template address field
        # in the table (ipV6Address -> string; NDFC validates the format).
        # IPv6/PREFIXv6 were removed: registering ipv6_addr made the guard reject it on
        # int_subif, where the native spec already supports it. See the slice.
        "hsrp_vipv6",
        "hsrp_groupv6",
        # Split redirects + ND suppress-RA, slice 0b_28: three public keys on each of the
        # three overlay parents. DISABLE_IP_REDIRECTS is native and stays out; registering
        # it would repeat the ipv6_addr defect because gie_guarded_keys() is not parent-scoped.
        "disable_ipv4_redirects",
        "disable_ipv6_redirects",
        "ipv6_nd_suppress_ra",
        # Dampening, slice 0b_6, corrected from child_pti to passthrough: seven keys on
        # int_routed_host only. Neither tested C9300v NX-OS image supports its CLI,
        # so these bindings have controller validation, not device validation.
        "enable_dampening", "dampening_half_life", "dampening_reuse", "dampening_suppress",
        "dampening_max_suppress", "dampening_restart", "dampening_restart_penalty",
        # ARP_TIMEOUT, slice 0b_3, registered: one public key on three
        # overlay parents; int_loopback does not declare it. One field, one child,
        # one CLI line, with no gate or dependencies. See phase41.
        "arp_timeout",
        # PIM, slice 0b_31: three public keys across eight rows, distributed unevenly:
        # sparse on four parents, dr_priority on three (loopbacks do not elect a DR),
        # and bfd_instance on int_routed_host only. See phase42.
        "enable_pim_sparse", "pim_dr_priority", "enable_pim_bfd_instance",
        # IPv6 link-local, slice 0b_32: one public key on three overlay parents,
        # excluding int_loopback. The parent nvPair is `IPv6_LINK_LOCAL`, with a lowercase
        # v; the parent translates it to the uppercase name expected by the child.
        "ipv6_link_local",
        # MACSEC, slice 0b_33: four public keys on int_routed_host, the only parent that
        # declares them. The enable flag and object names (keychain and policy references)
        # are not secrets, hence no_log false. See phase44.
        "enable_macsec_interface_policy", "macsec_key_chain_name", "macsec_policy_name",
        "macsec_fallback_key_chain_name",
        # Batch 2, slice 0b_34: three unrelated fields on two parents. int_vlan reuses
        # ipv4_acl_in from int_routed_host, demonstrating why bindings are keyed by
        # (parent, nvpair). The other two public keys are new.
        "private_vlan_mapping", "enable_vpc_peer_link",
        "ospf_advertise_subnet",
        # BFD, slice 0b_24 and the eight rows of 0b_4/0b_5 committed with their mechanism
        # corrected from child_pti to passthrough. Four public keys; disable_bfd_echo was
        # already here, from int_routed_host.
        "enable_bfd_interval", "bfd_tx_interval", "bfd_min_rx_interval", "bfd_multiplier",
        # SMU 017 slice 0b_37. enable_cdp is registered but NOT guarded: the native spec serves it on other parents.
        # The same holds for enable_qos and qos_policy (slice pl1) and the storm-control keys (slice ul1).
        "enable_evpn_multisite_dci_tracking", "logging_event_port_link_status",
        # Slice vm1. Neither key is native on any profile, so both are guarded.
        "enable_vlan_mapping", "vlan_mapping_entries",
        # Slice dr1. Not native on any interface profile (the SVI uses the numbered dhcp_server_addr fields).
        "dhcp_servers",
        # Lot rp5: the NetFlow sampler, the only new public key of the lot.
        "netflow_sampler",
    }
    # The withdrawn fabric-loopback key. It is registered nowhere, so it is guarded nowhere --
    # the module rejects it by name instead, which is a different mechanism with a different
    # message.
    assert "enable_ospf_auth_message_digest" not in gie_guarded_keys()
    # Lot a4_3_lacp: registered on the dot1q-tunnel port-channel, native elsewhere, so not guarded.
    assert not {"disable_lacp_suspend_individual", "lacp_port_priority", "lacp_rate", "orphan_port", "duplex"} & gie_guarded_keys()

    # INVERTED. These two used to assert the opposite, and the reason they did is gone.
    #
    # They were child_pti on int_fabric_loopback_11_1, and dcnm_intf_validate_ospf_auth_key_input
    # owned their invalid-parent check; letting the generic guard fire first would have silently
    # replaced that validator's message ("supported only on fabric loopback interfaces...").
    # Both the capability and the validator were withdrawn. Nothing owns the check now except
    # the generic guard -- so they MUST be in this set, or ospf_auth_key on a parent that does
    # not declare it would be accepted and quietly dropped.
    assert "ospf_auth_key_id" in gie_guarded_keys()
    assert "ospf_auth_key" in gie_guarded_keys()
    assert "ospf_authentication_key" in gie_guarded_keys()


def test_invalid_parent_key_flags_flowcontrol_on_wrong_parent():
    # routed/monitor/dot1q eth parents do not register flowcontrol_receive
    for parent in ("int_routed_host", "int_monitor_ethernet", "int_dot1q_tunnel_host", None):
        assert gie_invalid_parent_key(parent, ["mode", "flowcontrol_receive"]) == "flowcontrol_receive"


def test_invalid_parent_key_ok_on_valid_parents():
    assert gie_invalid_parent_key(TRUNK, ["mode", "flowcontrol_receive"]) is None
    assert gie_invalid_parent_key(ACCESS, ["mode", "flowcontrol_receive"]) is None


def test_invalid_parent_key_ignores_wholly_unknown_field():
    # a field not in the registry is left to the legacy discard path (not reported here)
    assert gie_invalid_parent_key("int_routed_host", ["mode", "some_legacy_field"]) is None


def _parent_guard_obj(profile):
    obj = object.__new__(dcnm_interface.DcnmIntf)
    obj.config = [{"name": "eth1/4", "type": "eth", "profile": profile}]
    obj.dcnm_version = 12
    obj.pol_types = {12: {
        "eth_trunk": TRUNK,
        "eth_access": ACCESS,
        "eth_routed": "int_routed_host",
    }}
    obj.module = mock.Mock()
    obj.module.fail_json.side_effect = RuntimeError("fail_json")
    return obj


def test_module_parent_guard_rejects_registered_key_before_legacy_filtering():
    obj = _parent_guard_obj({"mode": "routed", "flowcontrol_receive": "on"})
    with pytest.raises(RuntimeError, match="fail_json"):
        obj.dcnm_intf_gie_validate_parent_bindings()
    assert "flowcontrol_receive" in obj.module.fail_json.call_args.kwargs["msg"]
    assert "No template metadata was queried and no change was sent" in (
        obj.module.fail_json.call_args.kwargs["msg"]
    )


def test_module_parent_guard_accepts_both_registered_parents():
    for mode in ("trunk", "access"):
        obj = _parent_guard_obj({"mode": mode, "flowcontrol_receive": "on"})
        obj.dcnm_intf_gie_validate_parent_bindings()
        obj.module.fail_json.assert_not_called()


def test_module_parent_guard_preserves_unknown_legacy_discard_behavior():
    obj = _parent_guard_obj({"mode": "routed", "unknown_legacy_key": "x"})
    obj.dcnm_intf_gie_validate_parent_bindings()
    obj.module.fail_json.assert_not_called()


# ---- the rejection message has to name the reason the engine actually refused ----
#
# This guard catches GieBindingError, which the engine raises for FOUR different reasons, and
# then builds its own message. Each reason needs its own branch: without one the message falls
# back to describing the native type, and says something both wrong and useless.
#
# Measured on a live fabric. `arp_timeout: 30` against a 60..28800 binding answered:
#
#     'arp_timeout' must be a native integer, given an integer
#
# -- a sentence that contradicts itself and never mentions the 60 the operator has to fix. 45
# rows across 20 public keys declare a range, so it was never about arp_timeout; no earlier
# round hit it because every negative stage so far exercised TEMPLATE dependency rules rather
# than the registry's own bounds.

def _guard_msg(profile):
    obj = _parent_guard_obj(profile)
    with pytest.raises(RuntimeError, match="fail_json"):
        obj.dcnm_intf_gie_validate_parent_bindings()
    return obj.module.fail_json.call_args.kwargs["msg"]


@pytest.mark.parametrize("value", [30, 59, 0, 28801, 100000])
def test_an_out_of_range_integer_message_names_the_range(value):
    msg = _guard_msg({"mode": "routed", "arp_timeout": value})
    assert "arp_timeout" in msg
    assert "range 60..28800" in msg, (
        "the message must name the bound the operator has to satisfy; got: {0}".format(msg)
    )
    # The self-contradicting form this test exists to prevent.
    assert "must be a native integer, given an integer" not in msg


def test_a_zero_minimum_is_printed_as_a_bound_not_as_unbounded():
    """A minimum of 0 is a real bound and must appear as 0.

    Four registered keys have one: hsrp_groupv6, hsrp_preempt_delay_minimum, ospf_priority and
    ospf_auth_key_id. ospf_priority is on the routed parent this fixture reaches, 0..255.
    """
    msg = _guard_msg({"mode": "routed", "ospf_priority": 256})
    assert "range 0..255" in msg, msg


def test_a_bound_declared_alone_still_reaches_the_range_branch(monkeypatch):
    """The reason the branch tests ``is not None`` rather than truthiness.

    Measured: 0 of the 228 rows declare only one of the two bounds, so today a plain
    ``min_value or max_value`` would reach this branch anyway -- every row with a 0 minimum
    also has a maximum that makes the `or` true. The guard is for the FIRST row that declares a
    minimum of 0 and no maximum, where truthiness would drop the range from the message and
    send the operator back to "must be a native integer, given an integer".

    Asserted on a synthetic binding, because asserting it on the real table is impossible while
    no such row exists -- and writing a test that cannot fail would be worse than no test. A
    sabotage run confirms it: replacing ``is not None`` with ``or`` fails this case and only
    this case.
    """
    from ansible_collections.cisco.dcnm.plugins.modules import dcnm_interface as mod

    real = mod.resolve_binding

    def solo_min(parent, key):
        b = real(parent, key)
        if b is not None and key == "arp_timeout":
            b = dict(b, min_value=0)
            b.pop("max_value", None)
        return b

    monkeypatch.setattr(mod, "resolve_binding", solo_min)
    msg = _guard_msg({"mode": "routed", "arp_timeout": -1})
    assert "range 0..unbounded" in msg, msg
    assert "must be a native integer, given an integer" not in msg


def test_every_reason_the_engine_refuses_a_value_is_named_in_the_message():
    """One case per branch, so a fifth reason added later fails here instead of silently
    falling back to the native-type wording."""
    # native type: a string where the binding wants a boolean
    assert "boolean" in _guard_msg({"mode": "routed", "disable_lldp_transmit": "yes"})
    # enum membership
    assert "one of:" in _guard_msg({"mode": "trunk", "guard_mode": "not_a_choice"})
    # string length: acl_filter is 1..64
    assert "length 1..64" in _guard_msg({"mode": "trunk", "acl_filter": "x" * 65})
    # numeric range
    assert "range 60..28800" in _guard_msg({"mode": "routed", "arp_timeout": 30})


# ---- module path: intent survives profile -> validated field -> parent nvPair -> payload ----


def _trunk_delem(val=None):
    prof = {"mode": "trunk", "bpdu_guard": "true", "port_type_fast": True, "mtu": "jumbo",
            "speed": "Auto", "allowed_vlans": "all", "native_vlan": "", "orphan_port": False,
            "cmds": None, "description": "test", "admin_state": True, "enable_cdp": True,
            "enable_pfc": False, "enable_monitor": False, "duplex": "auto", "enable_qos": False,
            "qos_policy": "", "queuing_policy": "", "fec": "auto"}
    if val is not None:
        prof["flowcontrol_receive"] = val
    return {"name": "eth1/4", "type": "eth", "switch": ["10.1.1.1"], "deploy": True, "profile": prof}


def _intf_trunk():
    return {"deploy": True, "policy": "int_trunk_host", "interfaceType": "INTERFACE_ETHERNET",
            "interfaces": [{"serialNumber": "", "interfaceType": "INTERFACE_ETHERNET", "ifName": "",
                            "fabricName": "test_fabric", "nvPairs": {"SPEED": "Auto"}}]}


def _intf_obj(ndfc_version, patch_version=PATCH):
    m = object.__new__(dcnm_interface.DcnmIntf)
    m.ndfc_version = ndfc_version
    m.patch_version = patch_version
    return m


def test_module_path_flowcontrol_on_reaches_payload_nvpair():
    m, intf = _intf_obj("12.6.0.267"), _intf_trunk()
    m.dcnm_intf_get_eth_payload(_trunk_delem("on"), intf, "profile")
    assert intf["interfaces"][0]["nvPairs"]["flowcontrolReceive"] == "on"


def test_module_path_flowcontrol_off_reaches_payload_nvpair():
    m, intf = _intf_obj("12.6.0.267"), _intf_trunk()
    m.dcnm_intf_get_eth_payload(_trunk_delem("off"), intf, "profile")
    assert intf["interfaces"][0]["nvPairs"]["flowcontrolReceive"] == "off"


def test_module_path_flowcontrol_omitted_absent_from_payload():
    m, intf = _intf_obj("12.6.0.267"), _intf_trunk()
    m.dcnm_intf_get_eth_payload(_trunk_delem(None), intf, "profile")
    assert "flowcontrolReceive" not in intf["interfaces"][0]["nvPairs"]


# ---- module compare/HAVE path: idempotency, preservation, parent transition ----

_OMITTED = object()


def _compare_payload(parent, flow=_OMITTED, description="same"):
    nvpairs = {"DESC": description}
    if flow is not _OMITTED:
        nvpairs["flowcontrolReceive"] = flow
    return {
        "deploy": False,
        "policy": parent,
        "interfaceType": "INTERFACE_ETHERNET",
        "interfaces": [{
            "serialNumber": "SN1",
            "interfaceType": "INTERFACE_ETHERNET",
            "ifName": "Ethernet1/4",
            "fabricName": "FAB1",
            "nvPairs": nvpairs,
        }],
    }


def _compare_obj(state, parent, want_flow=_OMITTED, have_flow=_OMITTED,
                 want_description="same", have_description="same",
                 have_parent=None):
    module = mock.Mock()
    module.params = {"fabric": "FAB1", "config": [], "state": state,
                     "patch_version": PATCH}
    module.check_mode = False
    with mock.patch.object(
        dcnm_interface, "dcnm_version_supported",
        return_value=(12, "12.6.0.267"),
    ):
        obj = dcnm_interface.DcnmIntf(module)
    obj.want = [_compare_payload(parent, want_flow, want_description)]
    have = _compare_payload(
        have_parent or parent, have_flow, have_description
    )
    have.pop("deploy")
    obj.have = [have]
    pb = {
        "ifname": "Ethernet1/4",
        "sno": "SN1",
        "fabric": "FAB1",
        "policy": parent,
        "description": want_description,
    }
    if want_flow is not _OMITTED:
        pb["flowcontrol_receive"] = want_flow
    obj.pb_input = [pb]
    return obj


@pytest.mark.parametrize("parent", [TRUNK, ACCESS])
@pytest.mark.parametrize("value", ["on", "off"])
def test_flowcontrol_compare_idempotent_on_both_parents(parent, value):
    obj = _compare_obj("merged", parent, value, value)
    obj.dcnm_intf_compare_want_and_have("merged")
    assert obj.diff_replace == []
    assert obj.changed_dict[0]["merged"] == []


@pytest.mark.parametrize("parent", [TRUNK, ACCESS])
@pytest.mark.parametrize("state", ["merged", "replaced", "overridden"])
def test_flowcontrol_compare_drift_is_exact_native_delta(parent, state):
    obj = _compare_obj(state, parent, "off", "on")
    obj.dcnm_intf_compare_want_and_have(state)
    assert len(obj.diff_replace) == 1
    sent = obj.diff_replace[0]["interfaces"][0]["nvPairs"]
    assert sent["flowcontrolReceive"] == "off"
    assert isinstance(sent["flowcontrolReceive"], str)
    reported = obj.changed_dict[0][state][0]["interfaces"][0]["nvPairs"]
    assert reported == {"flowcontrolReceive": "off"}


@pytest.mark.parametrize("parent", [TRUNK, ACCESS])
@pytest.mark.parametrize("state", ["replaced", "overridden"])
def test_omitted_flowcontrol_under_replaced_follows_the_withdrawal_contract(parent, state):
    """THIS EXPECTATION WAS DELIBERATELY CHANGED. The previous one was:

        assert sent["flowcontrolReceive"] == "on"
        assert reported == {"DESC": "new"}

    i.e. an unrelated description edit re-sent the controller's configured value, so the
    field could never be cleared by omitting it. That is F1. Under the approved contract
    `replaced` and retained `overridden` treat omission as a withdrawal request, and this
    binding carries a MEASURED reset on int_access_host ("off") while int_trunk_host
    carries none -- which is exactly why this test is parametrized over both parents
    rather than asserting one outcome everywhere.

    The `merged` control below is untouched.
    """
    binding = resolve_binding(parent, "flowcontrol_receive")
    reset = binding.get("reset_wire")
    obj = _compare_obj(
        state, parent, _OMITTED, "on",
        want_description="new", have_description="old",
    )
    obj.dcnm_intf_compare_want_and_have(state)
    sent = obj.diff_replace[0]["interfaces"][0]["nvPairs"]
    reported = obj.changed_dict[0][state][0]["interfaces"][0]["nvPairs"]
    if reset is None:
        assert sent["flowcontrolReceive"] == "on"
        assert reported == {"DESC": "new"}
    else:
        assert sent["flowcontrolReceive"] == reset
        assert reported == {"DESC": "new", "flowcontrolReceive": reset}, (
            "the withdrawal was sent but not reported")


@pytest.mark.parametrize("parent", [TRUNK, ACCESS])
def test_omitted_flowcontrol_is_preserved_under_merged(parent):
    """The preserved historical control. `merged` has no withdrawal contract."""
    obj = _compare_obj(
        "merged", parent, _OMITTED, "on",
        want_description="new", have_description="old",
    )
    obj.dcnm_intf_compare_want_and_have("merged")
    # An EXISTING interface lands in diff_replace whatever the state -- merging into one
    # is still a modify.
    sent = obj.diff_replace[0]["interfaces"][0]["nvPairs"]
    assert sent["flowcontrolReceive"] == "on"
    reported = obj.changed_dict[0]["merged"][0]["interfaces"][0]["nvPairs"]
    assert reported == {"DESC": "new"}, (
        "merged reported a withdrawal it must not perform: %s" % reported)


@pytest.mark.parametrize("parent", [TRUNK, ACCESS])
@pytest.mark.parametrize("state", ["replaced", "overridden"])
@pytest.mark.parametrize("malformed", [True, "bogus"])
def test_malformed_have_flowcontrol_fails_before_diff(
    parent, state, malformed
):
    obj = _compare_obj(
        state, parent, _OMITTED, malformed,
        want_description="new", have_description="old",
    )
    obj.module.fail_json.side_effect = RuntimeError("fail closed")
    with pytest.raises(RuntimeError, match="fail closed"):
        obj.dcnm_intf_compare_want_and_have(state)
    msg = obj.module.fail_json.call_args.kwargs["msg"]
    assert "authoritative controller value" in msg
    assert "no change was sent" in msg
    assert obj.diff_replace == []


def test_explicit_flowcontrol_survives_legacy_parent_transition():
    obj = _compare_obj(
        "replaced", TRUNK, "on", _OMITTED,
        have_parent="int_routed_host",
    )
    obj.dcnm_intf_compare_want_and_have("replaced")
    assert obj.diff_replace[0]["policy"] == TRUNK
    assert (
        obj.diff_replace[0]["interfaces"][0]["nvPairs"]["flowcontrolReceive"]
        == "on"
    )


def test_missing_have_uses_existing_authority_gate_before_diff():
    obj = _compare_obj("merged", TRUNK, "on", _OMITTED)
    obj.have = []
    obj.dcnm_intf_require_detail_authority = mock.Mock(
        side_effect=RuntimeError("authoritative HAVE unavailable")
    )
    with pytest.raises(RuntimeError, match="authoritative HAVE unavailable"):
        obj.dcnm_intf_compare_want_and_have("merged")
    obj.dcnm_intf_require_detail_authority.assert_called_once_with(
        "Ethernet1/4", "SN1"
    )
    assert obj.diff_create == [] and obj.diff_replace == []


def test_check_mode_diff_keeps_native_flowcontrol_string():
    obj = _compare_obj("merged", TRUNK, "off", "on")
    obj.module.check_mode = True
    obj.dcnm_intf_compare_want_and_have("merged")
    value = obj.changed_dict[0]["merged"][0]["interfaces"][0]["nvPairs"][
        "flowcontrolReceive"
    ]
    assert value == "off" and isinstance(value, str)


def test_query_keeps_controller_flowcontrol_string_without_normalization(monkeypatch):
    obj = _compare_obj("query", TRUNK)
    obj.intf_info = [{"name": "eth1/4", "switch": ["leaf-101"]}]
    obj.ip_sn = {"leaf-101": "SN1"}
    obj.dcnm_extract_if_name = lambda info: (
        "Ethernet1/4", "INTERFACE_ETHERNET"
    )
    raw = {"nvPairs": {"flowcontrolReceive": "on"}}
    monkeypatch.setattr(
        dcnm_interface,
        "dcnm_send",
        lambda module, method, path: {"RETURN_CODE": 200, "DATA": [raw]},
    )
    obj.dcnm_intf_get_diff_query()
    assert obj.result["response"][0]["nvPairs"]["flowcontrolReceive"] == "on"
    assert isinstance(
        obj.changed_dict[0]["query"][0]["nvPairs"]["flowcontrolReceive"],
        str,
    )


# ---- exact registry contract for the OSPF legacy-key pair ----

def test_a19_pair_is_not_carried_forward():
    """child_pti bindings must stay out of the passthrough carry-forward set.

    Carry-forward preserves an authoritative HAVE value when the key is omitted. For this
    pair, omission is how the operator CLEARS the key, so carrying it forward would make
    removal impossible.
    """
    carried = {b["profile_key"] for b in gie_carry_forward_bindings(LOOPBACK)}
    assert carried.isdisjoint({"ospf_auth_key_id", "ospf_auth_key"})


# ---- native-type acceptance: str SUBCLASSES must pass (regression guard) ----
#
# Ansible never hands a module a plain `str`. A value that came from a playbook arrives as
# AnsibleUnicode, a str subclass. The engine originally checked `type(value) is native_type`,
# which is exact and rejects subclasses, so every string/enum binding was unusable end to end
# while these unit tests -- passing literal `str` -- kept passing.
#
# Every case below is therefore driven with a subclass, not a plain str. A locally defined
# subclass proves the semantics independently of the Ansible version; the AnsibleUnicode case
# proves the real one.


class _SubStr(str):
    """Stand-in for AnsibleUnicode: any str subclass must be accepted."""


def _ansible_unicode(value):
    try:
        from ansible.parsing.yaml.objects import AnsibleUnicode
    except ImportError:  # pragma: no cover - depends on the installed ansible-core
        return None
    return AnsibleUnicode(value)


@pytest.mark.parametrize("wrap", [_SubStr, _ansible_unicode], ids=["str_subclass", "AnsibleUnicode"])
def test_string_and_enum_bindings_accept_str_subclasses(wrap):
    # Deliberately not shaped like a real key. The assertion is an identity round-trip, so the
    # content is irrelevant -- but a 16-hex-character literal reads as a credential to a secret
    # scanner and invites someone to copy it into a playbook.
    key = wrap("example-ospf-key")
    if key is None:
        pytest.skip("AnsibleUnicode not importable in this ansible-core")
    # OSPF key string binding
    # Was the retired loopback ospf_auth_key. Any plain-string binding proves the same thing:
    # the check is that a str SUBCLASS is accepted, not which field carries it.
    assert gie_validate_binding_value(ROUTED, "ospf_tag", wrap("WP98")) == "WP98"
    # The enum and string bindings: the same defect made these unusable too.
    assert gie_validate_binding_value(TRUNK, "flowcontrol_receive", wrap("on")) == "on"
    assert gie_validate_binding_value(TRUNK, "acl_filter", wrap("MY_ACL")) == "MY_ACL"


def test_accepting_subclasses_does_not_make_bool_and_int_interchangeable():
    """isinstance(True, int) is True in Python, so a naive isinstance relaxation would let a
    boolean satisfy an integer binding and reach NDFC as 1 (or an int satisfy a boolean).
    """
    with pytest.raises(GieBindingError):
        gie_validate_binding_value(ROUTED, "ospf_cost", True)
    with pytest.raises(GieBindingError):
        gie_validate_binding_value(ROUTED, "enable_ospf", 1)
    # and the legitimate natives still pass
    assert gie_validate_binding_value(ROUTED, "ospf_cost", 17) == 17
    assert gie_validate_binding_value(ROUTED, "enable_ospf", True) is True


# ---- HAVE values: the input contract must not be applied to controller state ----
#
# These are the ACTUAL values NDFC returned for (int_trunk_host) and
# Ethernet1/4 (int_access_host) on a freshly deployed fabric, captured from
# GET /rest/interface. They are not invented: the whole point is that the registry's input
# contract does not describe what the controller stores.
#
# Applying the input contract to them made `state: overridden` abort on any explicitly
# declared host interface, which is every real deployment.

NDFC_TRUNK_HAVE = {
    "acl_filter": "",           # no ACL configured -- shorter than the registered min_length 1
    "disable_lldp_transmit": "false",    # NDFC encodes booleans as strings
    "flowcontrol_receive": "off",
    "guard_mode": "no",
}


@pytest.mark.parametrize("pk,value", sorted(NDFC_TRUNK_HAVE.items()))
def test_real_controller_values_are_carried_forward_not_rejected(pk, value):
    assert gie_validate_binding_value(TRUNK, pk, value, value_source="have") == value


def test_empty_acl_filter_from_have_is_accepted_on_both_host_parents():
    """The regression that broke `state: overridden`.

    ACL_FILTER == "" means "no ACL", which is the normal state of a host interface. It is
    only invalid as *user input*, and carrying it forward asserts "leave as-is".
    """
    for parent in (TRUNK, ACCESS):
        assert gie_validate_binding_value(parent, "acl_filter", "", value_source="have") == ""


def test_have_still_fails_closed_on_values_that_cannot_be_relayed():
    """Relaxing the input contract must not turn HAVE into an anything-goes path.

    nvPairs is a flat scalar map: a dict, a list or None signals a malformed controller
    response, not an unfamiliar encoding, and must not be relayed into a later payload.
    """
    for bad in (None, {"a": 1}, ["a"], object()):
        with pytest.raises(GieBindingError):
            gie_validate_binding_value(TRUNK, "acl_filter", bad, value_source="have")


def test_have_still_enforces_registered_choices():
    """The enum guard is deliberately KEPT on the HAVE path.

    NDFC was measured to return real enum members ('off', 'no'), so this check never fires
    on legitimate data -- and it is the one that catches genuine garbage before it is
    relayed into a later full-payload update. Only the checks that were measured to fire on
    legitimate controller state (length bounds, and the native type of booleans) were
    dropped.

    test_malformed_have_flowcontrol_fails_before_diff covers the same property end to end
    through the comparator; this pins it at the engine boundary.
    """
    for bad in ("bogus", True):
        with pytest.raises(GieBindingError):
            gie_validate_binding_value(
                TRUNK, "flowcontrol_receive", bad, value_source="have"
            )
    # ...while the members NDFC actually returns are accepted
    for good in ("on", "off"):
        assert gie_validate_binding_value(
            TRUNK, "flowcontrol_receive", good, value_source="have"
        ) == good


def test_the_input_contract_is_unchanged_for_explicit_values():
    """The boolean read-back relaxation is scoped to value_source='have'.

    This used to also assert that ``acl_filter: ""`` was rejected on explicit input. That
    claim is gone deliberately: the empty string is how a plain-string binding is CLEARED,
    and rejecting it made such a field settable and never clearable. NDFC accepts ``""``,
    stores it, and withdraws the CLI line on deploy -- measured, see
    test_binding_values.py. The check below keeps a length assertion in this case
    by using the UPPER bound, which has no "unset" reading and is unchanged.
    """
    with pytest.raises(GieBindingError):
        gie_validate_binding_value(TRUNK, "acl_filter", "A" * 65)    # max_length 64
    with pytest.raises(GieBindingError):
        gie_validate_binding_value(TRUNK, "flowcontrol_receive", "maybe")   # not a choice
    with pytest.raises(GieBindingError):
        gie_validate_binding_value(TRUNK, "disable_lldp_transmit", "false")   # str where bool is required
    # an enum still fails closed on "": its "off" state is a named choice, never empty
    with pytest.raises(GieBindingError):
        gie_validate_binding_value(TRUNK, "flowcontrol_receive", "")
    # and the legitimate inputs still pass
    assert gie_validate_binding_value(TRUNK, "acl_filter", "MY_ACL") == "MY_ACL"
    assert gie_validate_binding_value(TRUNK, "flowcontrol_receive", "on") == "on"
    assert gie_validate_binding_value(TRUNK, "disable_lldp_transmit", True) is True
    # the clear path: "" on a plain string is accepted and means "remove the value"
    assert gie_validate_binding_value(TRUNK, "acl_filter", "") == ""


def test_subclass_acceptance_does_not_bypass_the_other_registered_checks():
    """Relaxing the type check must not relax length or choices.

    The length probe used to be ``ospf_auth_key`` with an empty ``_SubStr``. The empty string
    now legitimately clears a plain-string binding, so it no longer proves anything about
    length. It is replaced by ``acl_filter`` over its UPPER bound, which still exercises the
    same thing the case was written for: that a str SUBCLASS -- the form every playbook value
    actually arrives in -- is still measured against the registered bounds.
    """
    with pytest.raises(GieBindingError):
        gie_validate_binding_value(TRUNK, "acl_filter", _SubStr("A" * 65))  # max_length 64
    with pytest.raises(GieBindingError):
        gie_validate_binding_value(TRUNK, "flowcontrol_receive", _SubStr("nope"))
    with pytest.raises(GieBindingError):
        gie_validate_binding_value(LOOPBACK, "ospf_auth_key", 17)  # int is not a string


# ---- FLOWCONTROL_SEND: companion of the receive binding ----
#
# Driven with str SUBCLASSES, not literals. Every value that reaches a module from a playbook
# is wrapped in one (AnsibleUnicode or AnsibleUnsafeText were both observed in this codebase),
# and a test that passes a bare `str` cannot see a defect that only affects the wrapped form.
# That is exactly how these bindings stayed broken end to end while their unit tests were
# green.


@pytest.mark.parametrize("parent,mode", [(TRUNK, "trunk"), (ACCESS, "access")])
def test_flowcontrol_send_binding_shape(parent, mode):
    b = resolve_binding(parent, "flowcontrol_send")
    assert b is not None, "%s::flowcontrol_send missing" % parent
    assert b["parent_nvpair"] == "flowcontrolSend"
    assert b["type"] == "enum"
    assert tuple(b["valid_values"]) == ("on", "off")
    assert b["default_template"] == "off"
    assert isinstance(b["default_template"], str), "YAML 1.1 'off' must stay a string"
    assert b["applicable_interface_type"] == "eth"
    assert b["applicable_mode"] == mode
    assert b["min_ndfc_version"] == "12.6.0.267"
    # passthrough, like receive: the DSL consumes the value inline and creates no child.
    assert b["mechanism"] == "passthrough"


@pytest.mark.parametrize("parent", [TRUNK, ACCESS])
@pytest.mark.parametrize("value", ["on", "off"])
def test_flowcontrol_send_transports_a_wrapped_playbook_value(parent, value):
    wrapped = _SubStr(value)
    add, err = gie_contribute_nvpairs(parent, {"flowcontrol_send": wrapped}, "12.6.0.267", PATCH)
    assert err is None
    assert add == {"flowcontrolSend": value}


@pytest.mark.parametrize("parent", [TRUNK, ACCESS])
def test_flowcontrol_send_is_explicit_only(parent):
    """Omission contributes nothing and adds no spec entry.

    Omission is NOT "set off": for a passthrough binding the carry-forward preserves the
    controller's current value instead. Registering default_template would have turned
    omission into an assertion of 'off'.
    """
    add, err = gie_contribute_nvpairs(parent, {}, "12.6.0.267")
    assert err is None and "flowcontrolSend" not in add
    spec = {}
    gie_extend_prof_spec(spec, parent, {})
    assert "flowcontrol_send" not in spec
    gie_extend_prof_spec(spec, parent, {"flowcontrol_send": _SubStr("on")})
    assert spec["flowcontrol_send"] == {"type": "str", "choices": ["on", "off"]}


def test_flowcontrol_send_is_rejected_on_a_parent_that_does_not_register_it():
    """Being passthrough, the engine owns its invalid-parent guard."""
    assert gie_invalid_parent_key(LOOPBACK, ["flowcontrol_send"]) == "flowcontrol_send"
    assert gie_invalid_parent_key(PC_TRUNK, ["flowcontrol_send"]) == "flowcontrol_send"
    # ...and it is accepted on the two parents that do register it
    for parent in (TRUNK, ACCESS):
        assert gie_invalid_parent_key(parent, ["flowcontrol_send"]) is None


@pytest.mark.parametrize("parent", [TRUNK, ACCESS])
def test_flowcontrol_send_rejects_values_outside_the_enum(parent):
    for bad in (_SubStr("ON"), _SubStr("enabled"), _SubStr(""), True, 1):
        with pytest.raises(GieBindingError):
            gie_validate_binding_value(parent, "flowcontrol_send", bad)


def test_flowcontrol_send_public_documentation_matches_receive():
    documentation = yaml.safe_load(dcnm_interface.DOCUMENTATION)
    opts = documentation["options"]["config"]["suboptions"]["profile_eth"]["suboptions"]
    send, receive = opts["flowcontrol_send"], opts["flowcontrol_receive"]
    assert send["type"] == receive["type"] == "str"
    assert send["choices"] == receive["choices"] == ["on", "off"]
    assert "default" not in send, "explicit-only: a default would change omission semantics"


def test_flowcontrol_send_reaches_the_action_plugin_schema():
    """The action plugin keeps its OWN nvPairs mapping, unrelated to the registry.

    It is a plain dict in schemas.py, so a new profile key that is registered but not added
    there simply disappears from the pydantic model. Nothing else in the engine would catch
    that, which is why it is pinned here.

    PR725 R2 moved the registered keys from the legacy map to the checker's own table
    (R2_REGISTERED_BINDINGS), so the pin checks that table and, behaviourally, that the nvPair
    survives the expected-data construction and the pydantic model.
    """
    _assert_reaches_action_plugin_schema("trunk", "flowcontrol_send", "flowcontrolSend", "on")
    _assert_reaches_action_plugin_schema("trunk", "flowcontrol_receive", "flowcontrolReceive", "off")


def _assert_reaches_action_plugin_schema(mode, profile_key, nvpair, value):
    from ansible_collections.cisco.dcnm.plugins.action.tests.plugin_utils.pydantic_schemas.dcnm_interface import schemas

    assert schemas.R2_REGISTERED_BINDINGS[profile_key][0] == nvpair
    config = [{"name": "eth1/21", "type": "eth", "switch": ["192.0.2.11"], "profile": {"mode": mode, profile_key: value}}]
    expected = schemas.DcnmInterfaceQuerySchema.yaml_config_to_dict(config, "fabric-a", {"192.0.2.11": "SN0000000A1"}, diagnostics=[])
    parsed = schemas.DcnmInterfaceQuerySchema.model_validate(expected).model_dump(exclude_none=True)
    assert parsed["response"][0]["interfaces"][0]["nvPairs"][nvpair] == value


# ---- SPANNING_TREE_PORT_TYPE: the first registered field that is not independent ----


@pytest.mark.parametrize("parent,mode", [(TRUNK, "trunk"), (ACCESS, "access")])
def test_spanning_tree_port_type_binding_shape(parent, mode):
    b = resolve_binding(parent, "spanning_tree_port_type")
    assert b is not None, "%s::spanning_tree_port_type missing" % parent
    assert b["parent_nvpair"] == "spanningTreePortType"
    assert b["type"] == "enum"
    assert tuple(b["valid_values"]) == ("no", "network", "normal")
    assert b["default_template"] == "no"
    assert b["mechanism"] == "passthrough"
    assert b["applicable_interface_type"] == "eth"
    assert b["applicable_mode"] == mode


@pytest.mark.parametrize("parent", [TRUNK, ACCESS])
def test_spanning_tree_no_stays_a_string_not_a_boolean(parent):
    """YAML 1.1 turns an unquoted `no` into False. Both the registered choice list and the
    default must survive as the string 'no', or the enum silently stops matching what the
    template declares.
    """
    b = resolve_binding(parent, "spanning_tree_port_type")
    assert "no" in b["valid_values"]
    assert False not in b["valid_values"]
    assert isinstance(b["default_template"], str)
    assert gie_validate_binding_value(parent, "spanning_tree_port_type", _SubStr("no")) == "no"
    with pytest.raises(GieBindingError):
        gie_validate_binding_value(parent, "spanning_tree_port_type", False)


@pytest.mark.parametrize("parent", [TRUNK, ACCESS])
@pytest.mark.parametrize("value", ["no", "network", "normal"])
def test_spanning_tree_transports_a_wrapped_playbook_value(parent, value):
    add, err = gie_contribute_nvpairs(
        parent, {"spanning_tree_port_type": _SubStr(value)}, "12.6.0.267", PATCH
    )
    assert err is None
    assert add == {"spanningTreePortType": value}


@pytest.mark.parametrize("parent", [TRUNK, ACCESS])
def test_spanning_tree_rejects_values_outside_the_enum(parent):
    # 'edge' and 'edge trunk' are what the CLI ends up saying, but they are NOT registered
    # choices -- the template derives them from PORTTYPE_FAST_ENABLED, not from this field.
    for bad in (_SubStr("edge"), _SubStr("edge trunk"), _SubStr("NETWORK"), _SubStr(""), 1):
        with pytest.raises(GieBindingError):
            gie_validate_binding_value(parent, "spanning_tree_port_type", bad)


def test_spanning_tree_mutual_exclusion_is_not_expressed_in_the_registry():
    """Deliberate: the precondition lives in a field the registry does not own.

    The template rejects a non-"no" value while PORTTYPE_FAST_ENABLED is true
    (int_trunk_host:534, int_access_host:534), and true is the default on both sides. That
    relation is NOT registered, for two reasons:

      * it would need a new schema field for a single case -- the same `depends_on` that was
        already rejected as speculative during the OSPF migration;
      * PORTTYPE_FAST_ENABLED is handled by the module's legacy path and is absent from the
        registry, so a registry row cannot express a dependency on it.

    The engine therefore transports the value unconditionally and the template is left to
    reject it. This test pins that choice so nobody "fixes" it into the registry without
    first measuring how NDFC surfaces the rejection.
    """
    for parent in (TRUNK, ACCESS):
        b = resolve_binding(parent, "spanning_tree_port_type")
        assert "depends_on" not in b
        assert "conditional_requirement" not in b
        assert resolve_binding(parent, "port_type_fast") is None
        # transported without inspecting any other field
        add, err = gie_contribute_nvpairs(
            parent, {"spanning_tree_port_type": _SubStr("network")}, "12.6.0.267", PATCH
        )
        assert err is None and add == {"spanningTreePortType": "network"}


def test_spanning_tree_public_documentation_warns_about_port_type_fast():
    documentation = yaml.safe_load(dcnm_interface.DOCUMENTATION)
    opt = documentation["options"]["config"]["suboptions"]["profile_eth"]["suboptions"][
        "spanning_tree_port_type"
    ]
    assert opt["type"] == "str"
    assert opt["choices"] == ["no", "network", "normal"]
    assert "default" not in opt
    # The interaction is the single most surprising thing about this field: the default path
    # rejects it. It must be documented, or every first use fails.
    text = " ".join(opt["description"]).lower()
    assert "port_type_fast" in text


def test_spanning_tree_reaches_the_action_plugin_schema():
    _assert_reaches_action_plugin_schema("trunk", "spanning_tree_port_type", "spanningTreePortType", "network")
    _assert_reaches_action_plugin_schema("access", "spanning_tree_port_type", "spanningTreePortType", "normal")


if __name__ == "__main__":
    import sys
    sys.exit(pytest.main([__file__, "-q"]))
