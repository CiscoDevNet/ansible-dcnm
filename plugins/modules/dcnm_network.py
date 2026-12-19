#!/usr/bin/python
#
# Copyright (c) 2020-2025 Cisco and/or its affiliates.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from __future__ import absolute_import, division, print_function

__metaclass__ = type
__author__ = "Chris Van Heuveln, Shrishail Kariyappanavar, Karthik Babu Harichandra Babu, Praveen Ramoorthy"

DOCUMENTATION = """
---
module: dcnm_network
short_description: Add and remove Networks from a ND managed VXLAN fabric.
version_added: "0.9.0"
description:
    - "Add and remove Networks from a ND managed VXLAN fabric."
    - "For multisite (MSD) fabrics, child fabric configurations can be specified using the child_fabric_config parameter"
    - "The attribute _fabric_type (standalone, multisite_parent, multisite_child) is automatically detected and should not be manually specified by the user"
author: Chris Van Heuveln(@chrisvanheuveln), Shrishail Kariyappanavar(@nkshrishail) Praveen Ramoorthy(@praveenramoorthy)
options:
  fabric:
    description:
    - Name of the target fabric for network operations
    type: str
    required: yes
  patch_version:
    description:
    - ND software version used to enable version-gated features.
    - For C(ipv4_acl_in), specify the applicable patched release or ND 4.4.1 or later.
    - This is a control parameter and is not sent to the controller.
    type: str
    required: false
  _fabric_details:
    description:
    - INTERNAL PARAMETER - DO NOT USE
    - Fabric details dictionary automatically provided by the action plugin
    - Contains fabric_type, cluster_name, nd_version, and ndfc_version information
    - This parameter is used internally by the action plugin for MSD/MFD fabric processing
    type: dict
    required: false
    suboptions:
      fabric_type:
        description:
        - Type of fabric (multicluster_parent, multicluster_child, multisite_parent, multisite_child, standalone)
        type: str
        required: true
        choices: ['multicluster_parent', 'multicluster_child', 'multisite_parent', 'multisite_child', 'standalone']
      cluster_name:
        description:
        - Name of the cluster if applicable
        type: str
        required: false
        default: ''
      nd_version:
        description:
        - ND/NDFC version number used for API path selection
        - Automatically provided by action plugin
        - Module will fail if this is not provided by action plugin
        type: float
        required: false
      ndfc_version:
        description:
        - Exact normalized NDFC version used for feature validation
        - Automatically provided by action plugin
        type: str
        required: false
  state:
    description:
    - The state of ND after module completion.
    type: str
    choices:
      - merged
      - replaced
      - overridden
      - deleted
      - query
    default: merged
  deploy_mode:
    description:
    - Controls the deployment method when deploy is enabled
    - When set to 'switch' (default), deployments use switch-level API with serial numbers
    - When set to 'resource', deployments use resource-level API with network names
    - Multicluster parent network deployments use resource-level API internally
    - Applies to both create/deploy and delete/undeploy operations
    type: str
    required: false
    choices:
      - switch
      - resource
    default: switch
  config:
    description:
    - List of details of networks being managed. Not required for state deleted
    type: list
    elements: dict
    suboptions:
      net_name:
        description:
        - Name of the network being managed
        - This is the ND networkName, which identifies the network and cannot be
          changed after the network is created.
        - The "Network name" field of the ND GUI shows and edits the display name
          (O(config[].display_name)), not this value. After a network is renamed in
          the ND GUI, O(config[].net_name) must still be its original name.
        type: str
        required: true
      display_name:
        description:
        - Name of the network as shown in the ND GUI (ND displayName).
        - Setting a value different from the current display name of an existing
          network renames it in ND. This does not redeploy the network.
        - If not specified, a new network uses O(config[].net_name) and an existing
          network keeps its current display name.
        - Not supported for child fabrics of multisite or multicluster fabrics.
        type: str
        required: false
      vrf_name:
        description:
        - Name of the VRF to which the network belongs to
        - This field is required for L3 Networks. VRF name should not be specified
          or may be specified as "" for L2 networks
        type: str
      net_id:
        description:
        - ID of the network being managed
        - If not specified in the playbook, ND will auto-select an available net_id
        type: int
        required: false
      net_template:
        description:
        - Name of the config template to be used
        type: str
        default: 'Default_Network_Universal'
      net_extension_template:
        description:
        - Name of the extension config template to be used
        type: str
        default: 'Default_Network_Extension_Universal'
      vlan_id:
        description:
        - VLAN ID for the network.
        - If not specified in the playbook, ND will auto-select an available vlan_id
        type: int
        required: false
      routing_tag:
        description:
        - Routing Tag for the network profile
        type: int
        required: false
        default: 12345
      gw_ip_subnet:
        description:
        - Gateway with subnet for the network
        type: str
        required: false
      is_l2only:
        description:
        - Layer 2 only network
        - If specified as true, VRF Name(vrf_name) should not be specified or can be
          specified as ""
        type: bool
        required: false
        default: false
      vlan_name:
        description:
        - Name of the vlan configured
        - if > 32 chars enable, system vlan long-name on switch
        type: str
        required: false
      int_desc:
        description:
        - Description for the interface
        type: str
        required: false
      mtu_l3intf:
        description:
        - MTU for Layer 3 interfaces
        - Configured MTU value should be in range 68-9216
        type: int
        required: false
      arp_suppress:
        description:
        - ARP suppression
        - ARP suppression is only supported if SVI is present when Layer-2-Only is not enabled
        type: bool
        required: false
        default: false
      dhcp_srvr1_ip:
        description:
        - DHCP relay IP address of the first DHCP server
        - If dhcp_servers and dhcp_srvr1_ip are specified an error message is generated
            indicating these are mutually exclusive options
        - Not applicable at Multisite parent fabric level
        - DEPRECATED
        type: str
        required: false
      dhcp_srvr1_vrf:
        description:
        - VRF ID of first DHCP server
        - If not specified, will use same VRF as the network VRF
        - For ND version 3.1 and NDFC 12.1 dhcp_srvr1_vrf must be specified for dhcp_srvr1_ip
        - Not applicable at Multisite parent fabric level
        - DEPRECATED
        type: str
        required: false
      dhcp_srvr2_ip:
        description:
        - DHCP relay IP address of the second DHCP server
        - If dhcp_servers and dhcp_srvr2_ip are specified an error message is generated
            indicating these are mutually exclusive options
        - Not applicable at Multisite parent fabric level
        - DEPRECATED
        type: str
        required: false
      dhcp_srvr2_vrf:
        description:
        - VRF ID of second DHCP server
        - If not specified, will use same VRF as the network VRF
        - For ND version 3.1 and NDFC 12.1 dhcp_srvr2_vrf must be specified for dhcp_srvr2_ip
        - Not applicable at Multisite parent fabric level
        - DEPRECATED
        type: str
        required: false
      dhcp_srvr3_ip:
        description:
        - DHCP relay IP address of the third DHCP server
        - Not applicable at Multisite parent fabric level
        - If dhcp_servers and dhcp_srvr3_ip are specified an error message is generated
            indicating these are mutually exclusive options
        - DEPRECATED
        type: str
        required: false
      dhcp_srvr3_vrf:
        description:
        - VRF ID of third DHCP server
        - If not specified, will use same VRF as the network VRF
        - For ND version 3.1 and NDFC 12.1 dhcp_srvr3_vrf must be specified for dhcp_srvr3_ip
        - Not applicable at Multisite parent fabric level
        - DEPRECATED
        type: str
        required: false
      dhcp_servers:
        description:
        - List of DHCP server_vrf pairs where 'srvr_ip' is the IP key and 'srvr_vrf' is the VRF key
        - The 'srvr_vrf' key is optional, if not specified will use same VRF as the network VRF
        - For ND version 3.1 and NDFC 12.1 'srvr_vrf' must be specified for each DHCP server
        - This replaces dhcp_srvr1_ip, dhcp_srvr1_vrf, dhcp_srvr2_ip, dhcp_srvr2_vrf,
            dhcp_srvr3_ip, dhcp_srvr3_vrf
        - If both dhcp_servers and any of dhcp_srvr1_ip, dhcp_srvr1_vrf, dhcp_srvr2_ip,
            dhcp_srvr2_vrf, dhcp_srvr3_ip, dhcp_srvr3_vrf are specified an error message is generated
            indicating these are mutually exclusive options
        - Not applicable at Multisite parent fabric level
        type: list
        elements: dict
        required: false
      dhcp_loopback_id:
        description:
        - Loopback ID for DHCP Relay interface
        - Configured ID value should be in range 0-1023
        - Not applicable at Multisite parent fabric level
        type: int
        required: false
      multicast_group_address:
        description:
        - The multicast IP address for the network
        - Not applicable at Multisite parent fabric level
        type: str
        required: false
      gw_ipv6_subnet:
        description:
        - IPv6 Gateway with prefix for the network
        type: str
        required: false
      secondary_ip_gw1:
        description:
        - IP address with subnet for secondary gateway 1
        - NDFC versions from the minimum known-compatible 12.2.3.70 use an aggregate list and require gateways in slot order without gaps
        - Older versions keep the four positional fields; an unknown version with configured gateways fails before any write
        type: str
        required: false
      secondary_ip_gw2:
        description:
        - IP address with subnet for secondary gateway 2
        - See secondary_ip_gw1 for version compatibility and slot ordering
        type: str
        required: false
      secondary_ip_gw3:
        description:
        - IP address with subnet for secondary gateway 3
        - See secondary_ip_gw1 for version compatibility and slot ordering
        type: str
        required: false
      secondary_ip_gw4:
        description:
        - IP address with subnet for secondary gateway 4
        - See secondary_ip_gw1 for version compatibility and slot ordering
        type: str
        required: false
      trm_enable:
        description:
        - Enable Tenant Routed Multicast
        - Not applicable at Multisite parent fabric level
        type: bool
        required: false
        default: false
      route_target_both:
        description:
        - Enable both L2 VNI Route-Target
        type: bool
        required: false
        default: false
      l3gw_on_border:
        description:
        - Enable L3 Gateway on Border
        - Not applicable at Multisite parent fabric level
        type: bool
        required: false
        default: false
      netflow_enable:
        description:
        - Enable Netflow
        - Netflow is supported only if it is enabled on fabric
        - Netflow configs are supported on NDFC only
        - Not applicable at Multisite parent fabric level
        type: bool
        required: false
        default: false
      intfvlan_nf_monitor:
        description:
        - Interface Vlan Netflow Monitor
        - Applicable only if 'Layer 2 Only' is not enabled. Provide monitor name defined in fabric setting for Layer 3 Record
        - Netflow configs are supported on NDFC only
        type: str
        required: false
      ipv4_acl_in:
        description:
        - IPv4 access-list applied inbound on the SVI.
        - The access-list name must contain 1 to 64 characters.
        - Requires the top-level O(patch_version) option set to the applicable patched release or ND 4.4.1 or later.
        - Supported on standalone and parent fabrics only. It cannot be overridden in O(config[].child_fabric_config).
        - In C(state=merged), omitting this option preserves the value returned by the controller.
        type: str
        required: false
      vlan_nf_monitor:
        description:
        - Vlan Netflow Monitor
        - Provide monitor name defined in fabric setting for Layer 3 Record
        - Netflow configs are supported on NDFC only
        - Not applicable at Multisite parent fabric level
        type: str
        required: false
      xconnect:
        description:
        - Enable XConnect for a Layer-2-only network.
        - Supported only on standalone fabrics running ND 4.1/NDFC 12.4.1
          or later.
        - XConnect network attachments support dot1q ports only.
        - In C(state=merged), omitting this option preserves the value
          returned by the controller.
        type: bool
        required: false
      pvlan_type:
        description:
        - Private VLAN role of the network.
        - C(primary) uses the templates of a regular network. C(isolated) and
          C(community) use the C(Pvlan_Secondary_Network) template and are
          Layer 2 only.
        - Supported on standalone fabrics with C(ENABLE_PVLAN) enabled.
        - A new private VLAN network requires O(config[].net_id) and
          O(config[].vlan_id).
        - The type of an existing network cannot be changed. When this option
          is omitted, the type returned by the controller is kept in every
          state.
        - O(config[].attach[].ports) of a private VLAN network name Ethernet
          interfaces or port-channels. A vPC is attached by naming the
          port-channel of each peer; the peers may use different port-channel
          numbers. The interface must already be in the private VLAN mode the
          network type needs (host or trunk secondary for an isolated network,
          host for a community network, promiscuous or trunk promiscuous for a
          primary network), and that mode must already be deployed. The module
          neither reads nor changes the interface policy.
        - The interface policy must not configure a private VLAN association or
          mapping for the networks attached to that port. The network
          attachment supplies those lines, and a second source of the same
          line is not supported.
        - Remove the port from the network, with O(config[].deploy=true),
          before changing or deleting the interface.
        - On NDFC 12.6.0.267, removing a private VLAN network from a regular
          port-channel that is not part of a vPC also deleted the port-channel
          on the switch, while the controller kept its configuration and
          reported it in sync. This removal is not supported.
        - O(config[].attach[].tor_ports) is not supported for private VLAN
          networks.
        - The controller attaches a primary network to every switch where one
          of its secondary networks is attached, and an attached secondary
          network to every switch where its primary is attached later.
          C(replaced) and C(overridden) keep those attachments.
        - When O(config[].deploy) is true, the module also deploys the removal
          of a private VLAN network attachment on the switch that holds it,
          including a removal saved by an earlier run with
          O(config[].deploy=false). With O(deploy_mode=resource), the deploy
          also names the networks of the same private VLAN family that have
          saved changes on that switch.
        - To remove a private VLAN family from a promiscuous port and delete
          it, use O(deploy_mode=switch). On NDFC 12.6.0.267, O(state=deleted)
          named a routed primary attached to a promiscuous Ethernet port and
          its isolated and community networks attached to the same switch. The
          module removed the port mapping and the three networks from the
          switch at the first attempt, and a repeat made no change. This was
          measured on one switch.
        - A switch deployment can apply every pending change on the switch,
          including changes this task did not make.
        - With O(deploy_mode=resource), the same withdrawal failed on that
          controller. The deployment removed the secondary networks from the
          port mapping one at a time, and the switch rejected the removal of
          the last one.
        type: str
        choices: [primary, isolated, community]
        required: false
      pvlan_primary:
        description:
        - Name of the primary network for an isolated or community network.
          Required when the network is created.
        - The primary can be defined in the same task or already exist in the
          fabric. The module sends its network ID to the controller.
        - A primary network can have one isolated network and any number of
          community networks.
        - The primary of an existing network cannot be changed.
        type: str
        required: false
      attach:
        description:
        - List of network attachment details
        type: list
        elements: dict
        suboptions:
          ip_address:
            description:
            - IP address of the switch where the network will be attached or detached
            type: str
            required: true
          ports:
            description:
            - List of switch interfaces where the network will be attached
            type: list
            elements: str
            required: true
          deploy:
            description:
            - Per switch knob to control whether to deploy the attachment
            - This knob has been deprecated from Ansible NDFC Collection Version 2.1.0 onwards.
              There will not be any functional impact if specified in playbook.
            type: bool
            default: true
          tor_ports:
            description:
            - List of interfaces in the paired TOR switch for this leaf where the network will be attached
            - Please attach the same set of TOR ports to both the VPC paired switches.
            type: list
            elements: dict
            required: false
            suboptions:
              ip_address:
                description:
                - IP address of the TOR switch where the network will be attached
                type: str
                required: true
              ports:
                description:
                - List of TOR switch interfaces where the network will be attached
                type: list
                elements: str
                required: true
      deploy:
        description:
        - Global knob to control whether to deploy the attachment
        - Ansible NDFC Collection Behavior for Version 2.0.1 and earlier
        - This knob will create and deploy the attachment in ND only when set to "True" in playbook
        - Ansible NDFC Collection Behavior for Version 2.1.0 and later
        - Attachments specified in the playbook will always be created in DCNM.
          This knob, when set to "True",  will deploy the attachment in DCNM, by pushing the configs to switch.
          If set to "False", the attachments will be created in DCNM, but will not be deployed
        - Defaults to true. For MSD parent fabrics, this value is copied to child fabrics unless overridden at child level
        type: bool
        default: true
      child_fabric_config:
        description:
        - List of child fabric configurations for MSD (Multi-Site Domain) parent fabrics
        - Only valid when the fabric is an MSD parent fabric
        - Child fabric configurations cannot contain 'attach' parameter - attachments are managed at parent level only
        - Child-specific parameters like dhcp_loopback_id, l3gw_on_border, netflow_enable, etc. can be specified per child
        - Deploy setting defaults to parent's deploy value but can be overridden per child fabric
        type: list
        elements: dict
        required: false
        suboptions:
          fabric:
            description:
            - Name of the child fabric
            - Child fabric must be a member of the specified MSD parent fabric
            type: str
            required: true
          deploy:
            description:
            - Override deploy setting for this child fabric
            - If not specified, inherits the deploy value from parent fabric configuration
            type: bool
            required: false
          l3gw_on_border:
            description:
            - Child-specific Enable L3 Gateway on Border setting
            type: bool
            required: false
          netflow_enable:
            description:
            - Child-specific Enable Netflow setting
            - Netflow is supported only if it is enabled on fabric
            - Netflow configs are supported on NDFC only
            type: bool
            required: false
          multicast_group_address:
            description:
            - Child-specific multicast IP address for the network
            type: str
            required: false
          vlan_nf_monitor:
            description:
            - Child-specific Vlan Netflow Monitor
            - Provide monitor name defined in fabric setting for Layer 3 Record
            - Netflow configs are supported on NDFC only
            type: str
            required: false
          dhcp_loopback_id:
            description:
            - Child-specific Loopback ID for DHCP Relay interface
            - Configured ID value should be in range 0-1023
            type: int
            required: false
          dhcp_srvr1_ip:
            description:
            - Child-specific DHCP relay IP address of the first DHCP server
            - If dhcp_servers and dhcp_srvr1_ip are specified an error message is generated
                indicating these are mutually exclusive options
            - Not applicable at Multisite parent fabric level
            - DEPRECATED
            type: str
            required: false
          dhcp_srvr1_vrf:
            description:
            - Child-specific VRF ID of first DHCP server
            - If not specified, will use same VRF as the network VRF
            - For ND version 3.1 and NDFC 12.1 dhcp_srvr1_vrf must be specified for dhcp_srvr1_ip
            - Not applicable at Multisite parent fabric level
            - DEPRECATED
            type: str
            required: false
          dhcp_srvr2_ip:
            description:
            - Child-specific DHCP relay IP address of the second DHCP server
            - If dhcp_servers and dhcp_srvr2_ip are specified an error message is generated
                indicating these are mutually exclusive options
            - Not applicable at Multisite parent fabric level
            - DEPRECATED
            type: str
            required: false
          dhcp_srvr2_vrf:
            description:
            - Child-specific VRF ID of second DHCP server
            - If not specified, will use same VRF as the network VRF
            - For ND version 3.1 and NDFC 12.1 dhcp_srvr2_vrf must be specified for dhcp_srvr2_ip
            - Not applicable at Multisite parent fabric level
            - DEPRECATED
            type: str
            required: false
          dhcp_srvr3_ip:
            description:
            - Child-specific DHCP relay IP address of the third DHCP server
            - Not applicable at Multisite parent fabric level
            - If dhcp_servers and dhcp_srvr3_ip are specified an error message is generated
                indicating these are mutually exclusive options
            - DEPRECATED
            type: str
            required: false
          dhcp_srvr3_vrf:
            description:
            - Child-specific VRF ID of third DHCP server
            - If not specified, will use same VRF as the network VRF
            - For ND version 3.1 and NDFC 12.1 dhcp_srvr3_vrf must be specified for dhcp_srvr3_ip
            - Not applicable at Multisite parent fabric level
            - DEPRECATED
            type: str
            required: false
          dhcp_servers:
            description:
            - Child-specific List of DHCP server_vrf pairs where 'srvr_ip' is the IP key and 'srvr_vrf' is the VRF key
            - The 'srvr_vrf' key is optional, if not specified will use same VRF as the network VRF
            - For ND version 3.1 and NDFC 12.1 'srvr_vrf' must be specified for each DHCP server
            - This replaces dhcp_srvr1_ip, dhcp_srvr1_vrf, dhcp_srvr2_ip, dhcp_srvr2_vrf,
                dhcp_srvr3_ip, dhcp_srvr3_vrf
            - If both dhcp_servers and any of dhcp_srvr1_ip, dhcp_srvr1_vrf, dhcp_srvr2_ip,
                dhcp_srvr2_vrf, dhcp_srvr3_ip, dhcp_srvr3_vrf are specified an error message is generated
                indicating these are mutually exclusive options
            - Not applicable at Multisite parent fabric level
            type: list
            elements: dict
            required: false
          trm_enable:
            description:
            - Child-specific Enable Tenant Routed Multicast
            - Not applicable at Multisite parent fabric level
            type: bool
            required: false
            default: false

"""

EXAMPLES = """
# This module supports the following states:
#
# Merged:
#   Networks defined in the playbook will be merged into the target fabric.
#     - If the network does not exist it will be added.
#     - If the network exists but properties managed by the playbook are different
#       they will be updated if possible.
#     - Networks that are not specified in the playbook will be untouched.
#
# Replaced:
#   Networks defined in the playbook will be replaced in the target fabric.
#     - If the Networks does not exist it will be added.
#     - If the Networks exists but properties managed by the playbook are different
#       they will be updated if possible.
#     - Properties that can be managed by the module but are not specified
#       in the playbook will be deleted or defaulted if possible.
#     - Networks that are not specified in the playbook will be untouched.
#
# Overridden:
#   Networks defined in the playbook will be overridden in the target fabric.
#     - If the Networks does not exist it will be added.
#     - If the Networks exists but properties managed by the playbook are different
#       they will be updated if possible.
#     - Properties that can be managed by the module but are not specified
#       in the playbook will be deleted or defaulted if possible.
#     - Networks that are not specified in the playbook will be deleted.
#
# Deleted:
#   Networks defined in the playbook will be deleted.
#   If no Networks are provided in the playbook, all Networks present on that ND fabric will be deleted.
#
# Query:
#   Returns the current ND state for the Networks listed in the playbook.
#
# MSD (Multi-Site Domain) Fabric Support:
# - The module automatically detects fabric type (standalone, multisite_parent, multisite_child) using fabric associations API
# - For MSD parent fabrics, use child_fabric_config to specify child-specific network parameters
# - Child fabric configurations inherit deploy setting from parent unless explicitly overridden
# - Attachments (attach parameter) can only be specified at parent fabric level, not in child_fabric_config
# - When parent state is 'overridden', child fabrics use 'replaced' state (never 'overridden')
# - Deploy defaults to true for both parent and child configurations

# ===========================================================================
# Standalone Fabric Examples
# ===========================================================================
# ---------------------------------------------------------------------------
# STATE: MERGED - Merge Network Configuration
# ---------------------------------------------------------------------------

- name: Merge networks
  cisco.dcnm.dcnm_network:
    fabric: vxlan-fabric
    state: merged
    config:
      - net_name: ansible-net13
        vrf_name: Tenant-1
        net_id: 7005
        net_template: Default_Network_Universal
        net_extension_template: Default_Network_Extension_Universal
        vlan_id: 150
        gw_ip_subnet: '192.168.30.1/24'
        attach:
          - ip_address: 192.168.1.224
            ports: [Ethernet1/13, Ethernet1/14]
          - ip_address: 192.168.1.225
            ports: [Ethernet1/13, Ethernet1/14]
        deploy: true
      - net_name: ansible-net12
        vrf_name: Tenant-2
        net_id: 7002
        net_template: Default_Network_Universal
        net_extension_template: Default_Network_Extension_Universal
        vlan_id: 151
        gw_ip_subnet: '192.168.40.1/24'
        attach:
          - ip_address: 192.168.1.224
            ports: [Ethernet1/11, Ethernet1/12]
            tor_ports:
              - ip_address: 192.168.1.120
                ports: [Ethernet1/14, Ethernet1/15]
          - ip_address: 192.168.1.225
            ports: [Ethernet1/11, Ethernet1/12]
        deploy: false

- name: Merge a standalone Layer-2 XConnect network with dot1q attachments
  cisco.dcnm.dcnm_network:
    fabric: vxlan-fabric
    state: merged
    config:
      - net_name: ansible-xconnect-net
        is_l2only: true
        xconnect: true
        vlan_id: 152
        attach:
          - ip_address: 192.168.1.224
            ports: [Ethernet1/18]
          - ip_address: 192.168.1.225
            ports: [Ethernet1/18]
        deploy: true

- name: Configure an inbound IPv4 ACL on a supported ND controller
  cisco.dcnm.dcnm_network:
    fabric: vxlan-fabric
    patch_version: "{{ nd_patch_version }}"
    state: merged
    config:
      - net_name: ansible-acl-net
        vrf_name: Tenant-1
        ipv4_acl_in: TENANT-1-IN

# Rename a network: net_name stays the networkName set at creation,
# display_name is the name shown in the ND GUI.
- name: Rename network ansible-net13 to vMotion in the ND GUI
  cisco.dcnm.dcnm_network:
    fabric: vxlan-fabric
    state: merged
    config:
      - net_name: ansible-net13
        vrf_name: Tenant-1
        display_name: vMotion

- name: Create a private VLAN family and attach the isolated network to a switch
  cisco.dcnm.dcnm_network:
    fabric: vxlan-fabric
    state: merged
    config:
      - net_name: ansible-pvlan-primary
        net_id: 30010
        vlan_id: 2431
        is_l2only: true
        pvlan_type: primary
      - net_name: ansible-pvlan-isolated
        net_id: 30011
        vlan_id: 2432
        pvlan_type: isolated
        pvlan_primary: ansible-pvlan-primary
        attach:
          - ip_address: 192.168.1.224
      - net_name: ansible-pvlan-community
        net_id: 30012
        vlan_id: 2433
        pvlan_type: community
        pvlan_primary: ansible-pvlan-primary

- name: Create a routed private VLAN family with the primary on a promiscuous port
  cisco.dcnm.dcnm_network:
    fabric: vxlan-fabric
    state: merged
    config:
      - net_name: ansible-pvlan-routed
        vrf_name: Tenant-1
        net_id: 30020
        vlan_id: 2441
        gw_ip_subnet: '192.168.60.1/24'
        pvlan_type: primary
        attach:
          # Ethernet1/20 is already deployed in private VLAN promiscuous mode,
          # and its interface policy has no private VLAN mapping.
          - ip_address: 192.168.1.224
            ports: [Ethernet1/20]
        deploy: true
      - net_name: ansible-pvlan-routed-isolated
        net_id: 30021
        vlan_id: 2442
        pvlan_type: isolated
        pvlan_primary: ansible-pvlan-routed
        attach:
          - ip_address: 192.168.1.224
        deploy: true
      - net_name: ansible-pvlan-routed-community
        net_id: 30022
        vlan_id: 2443
        pvlan_type: community
        pvlan_primary: ansible-pvlan-routed
        attach:
          - ip_address: 192.168.1.224
        deploy: true

# ---------------------------------------------------------------------------
# STATE: REPLACED - Replace Network Configuration
# ---------------------------------------------------------------------------

- name: Replace networks
  cisco.dcnm.dcnm_network:
    fabric: vxlan-fabric
    state: replaced
    config:
      - net_name: ansible-net13
        vrf_name: Tenant-1
        net_id: 7005
        net_template: Default_Network_Universal
        net_extension_template: Default_Network_Extension_Universal
        vlan_id: 150
        gw_ip_subnet: '192.168.30.1/24'
        dhcp_servers:
          - srvr_ip: 192.168.1.1
            srvr_vrf: vrf_01
          - srvr_ip: 192.168.2.1
            srvr_vrf: vrf_02
          - srvr_ip: 192.168.3.1
            srvr_vrf: vrf_03
          - srvr_ip: 192.168.4.1
            srvr_vrf: vrf_04
          - srvr_ip: 192.168.5.1
            srvr_vrf: vrf_05
          - srvr_ip: 192.168.6.1
            srvr_vrf: vrf_06
          - srvr_ip: 192.168.7.1
            srvr_vrf: vrf_07
          - srvr_ip: 192.168.8.1
            srvr_vrf: vrf_08
          - srvr_ip: 192.168.9.1
            srvr_vrf: vrf_09
          - srvr_ip: 192.168.10.1
            srvr_vrf: vrf_10
        attach:
          - ip_address: 192.168.1.224
            # Replace the ports with new ports
            # ports: [Ethernet1/13, Ethernet1/14]
            ports: [Ethernet1/16, Ethernet1/17]
        # Delete this attachment
        # - ip_address: 192.168.1.225
        #   ports: [Ethernet1/13, Ethernet1/14]
        deploy: true
        # Dont touch this if its present on DCNM
        # - net_name: ansible-net12
        #   vrf_name: Tenant-2
        #   net_id: 7002
        #   net_template: Default_Network_Universal
        #   net_extension_template: Default_Network_Extension_Universal
        #   vlan_id: 151
        #   gw_ip_subnet: '192.168.40.1/24'
        #   attach:
        #     - ip_address: 192.168.1.224
        #       ports: [Ethernet1/11, Ethernet1/12]
        #     - ip_address: 192.168.1.225
        #       ports: [Ethernet1/11, Ethernet1/12]
        #   deploy: false

# ---------------------------------------------------------------------------
# STATE: OVERRIDDEN - Override all Networks
# ---------------------------------------------------------------------------

- name: Override networks
  cisco.dcnm.dcnm_network:
    fabric: vxlan-fabric
    state: overridden
    config:
      - net_name: ansible-net13
        vrf_name: Tenant-1
        net_id: 7005
        net_template: Default_Network_Universal
        net_extension_template: Default_Network_Extension_Universal
        vlan_id: 150
        gw_ip_subnet: '192.168.30.1/24'
        attach:
          - ip_address: 192.168.1.224
            # Replace the ports with new ports
            # ports: [Ethernet1/13, Ethernet1/14]
            ports: [Ethernet1/16, Ethernet1/17]
        # Delete this attachment
        # - ip_address: 192.168.1.225
        #   ports: [Ethernet1/13, Ethernet1/14]
        deploy: true
# Delete this network
# - net_name: ansible-net12
#   vrf_name: Tenant-2
#   net_id: 7002
#   net_template: Default_Network_Universal
#   net_extension_template: Default_Network_Extension_Universal
#   vlan_id: 151
#   gw_ip_subnet: '192.168.40.1/24'
#   attach:
#   - ip_address: 192.168.1.224
#     ports: [Ethernet1/11, Ethernet1/12]
#   - ip_address: 192.168.1.225
#     ports: [Ethernet1/11, Ethernet1/12]
#   deploy: false

# ---------------------------------------------------------------------------
# STATE: DELETED - Delete Networks
# ---------------------------------------------------------------------------

- name: Delete selected networks
  cisco.dcnm.dcnm_network:
    fabric: vxlan-fabric
    state: deleted
    config:
      - net_name: ansible-net13
        vrf_name: Tenant-1
        net_id: 7005
        net_template: Default_Network_Universal
        net_extension_template: Default_Network_Extension_Universal
        vlan_id: 150
        gw_ip_subnet: '192.168.30.1/24'
      - net_name: ansible-net12
        vrf_name: Tenant-2
        net_id: 7002
        net_template: Default_Network_Universal
        net_extension_template: Default_Network_Extension_Universal
        vlan_id: 151
        gw_ip_subnet: '192.168.40.1/24'
        deploy: false

# A switch deployment can also apply other pending changes on that switch.
- name: Remove a private VLAN family from its promiscuous port and delete it
  cisco.dcnm.dcnm_network:
    fabric: vxlan-fabric
    state: deleted
    deploy_mode: switch
    config:
      - net_name: ansible-pvlan-routed
      - net_name: ansible-pvlan-routed-isolated
      - net_name: ansible-pvlan-routed-community

- name: Delete all the networkss
  cisco.dcnm.dcnm_network:
    fabric: vxlan-fabric
    state: deleted

# ---------------------------------------------------------------------------
# STATE: QUERY - Query Networks
# ---------------------------------------------------------------------------

- name: Query Networks
  cisco.dcnm.dcnm_network:
    fabric: vxlan-fabric
    state: query
    config:
      - net_name: ansible-net13
      - net_name: ansible-net12

# ===========================================================================
# MSD (Multi-Site Domain) Fabric Examples
# ===========================================================================

# Note: The module automatically detects fabric type using fabric associations API.

# ---------------------------------------------------------------------------
# STATE: MERGED - Create/Update Networks on Parent and Child Fabrics
# ---------------------------------------------------------------------------

- name: MSD MERGE | Create a Network on Parent and extend to Child fabrics
  cisco.dcnm.dcnm_network:
    fabric: vxlan-parent-fabric  # Must be the Parent MSD fabric
    state: merged
    config:
      - net_name: ansible-net-msd-1
        vrf_name: Tenant-1
        net_id: 130001
        vlan_id: 2301
        net_template: Default_Network_Universal
        net_extension_template: Default_Network_Extension_Universal
        gw_ip_subnet: '192.168.12.1/24'
        routing_tag: 1234
        # Attachments are for switches at the Parent fabric
        attach:
          - ip_address: 192.168.10.203
            ports: [Ethernet1/13, Ethernet1/14]
          - ip_address: 192.168.10.204
            ports: [Ethernet1/13, Ethernet1/14]
        # Define how this Network behaves on each Child fabric
        child_fabric_config:
          - fabric: vxlan-child-fabric1
            l3gw_on_border: true
            dhcp_loopback_id: 204
            multicast_group_address: '239.1.1.1'
          - fabric: vxlan-child-fabric2
            l3gw_on_border: false
            dhcp_loopback_id: 205
        deploy: true
      - net_name: ansible-net-msd-2  # A second Network in the same task
        vrf_name: Tenant-2
        net_id: 130002
        vlan_id: 2302
        gw_ip_subnet: '192.168.13.1/24'
        child_fabric_config:
          - fabric: vxlan-child-fabric1
            netflow_enable: false
        # Attachments are for switches at the Parent fabric
        attach:
          - ip_address: 192.168.10.203
            ports: [Ethernet1/15, Ethernet1/16]
          - ip_address: 192.168.10.204
            ports: [Ethernet1/15, Ethernet1/16]

- name: MSD MERGE | Create Network with advanced DHCP and multicast settings
  cisco.dcnm.dcnm_network:
    fabric: vxlan-parent-fabric
    state: merged
    config:
      - net_name: ansible-net-advanced
        vrf_name: Tenant-1
        net_id: 130010
        vlan_id: 2310
        vlan_name: advanced_network_vlan2310
        gw_ip_subnet: '192.168.20.1/24'
        int_desc: "Advanced Network Configuration"
        mtu_l3intf: 9216
        arp_suppress: true
        route_target_both: true
        # Parent-specific DHCP settings
        dhcp_servers:
          - srvr_ip: 192.168.1.1
            srvr_vrf: management
          - srvr_ip: 192.168.1.2
            srvr_vrf: management
        # Child fabric configuration with different settings per child
        child_fabric_config:
          - fabric: vxlan-child-fabric1
            multicast_group_address: '239.2.1.1'
            dhcp_loopback_id: 210
            dhcp_srvr1_ip: '10.1.1.10'
            dhcp_srvr1_vrf: 'management'
          - fabric: vxlan-child-fabric2
            multicast_group_address: '239.2.2.1'
            l3gw_on_border: true
            deploy: false  # Override parent deploy setting
        attach:
          - ip_address: 192.168.10.203
            ports: [Ethernet1/17, Ethernet1/18]
          - ip_address: 192.168.10.204
            ports: [Ethernet1/17, Ethernet1/18]
        deploy: true  # Parent deploy setting, inherited by children unless overridden

# ---------------------------------------------------------------------------
# STATE: REPLACED - Replace Network configuration on Parent and Child Fabrics
# ---------------------------------------------------------------------------

- name: MSD REPLACE | Update Network properties on Parent and Child fabrics
  cisco.dcnm.dcnm_network:
    fabric: vxlan-parent-fabric
    state: replaced
    config:
      - net_name: ansible-net-msd-1
        vrf_name: Tenant-1
        net_id: 130001
        net_template: Default_Network_Universal
        net_extension_template: Default_Network_Extension_Universal
        vlan_id: 2301
        gw_ip_subnet: '192.168.12.1/24'
        mtu_l3intf: 9000  # Update MTU on Parent
        # Child fabric configs are replaced: child1 is updated
        child_fabric_config:
          - fabric: vxlan-child-fabric1
            l3gw_on_border: false  # Value is updated
            dhcp_loopback_id: 205  # Value is updated
        attach:
          - ip_address: 192.168.10.203
          # Delete this attachment
          # - ip_address: 192.168.10.204
          # Create the following attachment
          - ip_address: 192.168.10.205
            ports: [Ethernet1/13, Ethernet1/14]
      # Dont touch this if its present on ND
      # - net_name: ansible-net-msd-2
      #   vrf_name: Tenant-2
      #   net_id: 130002
      #   net_template: Default_Network_Universal
      #   net_extension_template: Default_Network_Extension_Universal
      #   attach:
      #   - ip_address: 192.168.10.203
      #     ports: [Ethernet1/15, Ethernet1/16]
      #   - ip_address: 192.168.10.204
      #     ports: [Ethernet1/15, Ethernet1/16]

- name: MSD REPLACE | Update Network with netflow configuration
  cisco.dcnm.dcnm_network:
    fabric: vxlan-parent-fabric
    state: replaced
    config:
      - net_name: ansible-net-advanced
        vrf_name: Tenant-1
        net_id: 130010
        vlan_id: 2310
        gw_ip_subnet: '192.168.20.1/24'
        # Parent settings
        arp_suppress: false  # Updated value
        # Child fabric configuration updates
        child_fabric_config:
          - fabric: vxlan-child-fabric1
            netflow_enable: true
            vlan_nf_monitor: NETFLOW_MONITOR_2  # Updated monitor
            multicast_group_address: '239.2.1.2'  # Updated address

# ---------------------------------------------------------------------------
# STATE: OVERRIDDEN - Override all Networks on Parent and Child Fabrics
# ---------------------------------------------------------------------------

- name: MSD OVERRIDE | Override all Networks ensuring only specified ones exist
  cisco.dcnm.dcnm_network:
    fabric: vxlan-parent-fabric
    state: overridden
    config:
      - net_name: ansible-net-production
        vrf_name: Tenant-Production
        net_id: 140001
        vlan_id: 3001
        gw_ip_subnet: '172.16.1.1/24'
        int_desc: "Production Network for critical workloads"
        child_fabric_config:
          - fabric: vxlan-child-fabric1
            l3gw_on_border: true
            netflow_enable: true
          - fabric: vxlan-child-fabric2
            l3gw_on_border: true
            netflow_enable: true
        attach:
          - ip_address: 192.168.10.203
            ports: [Ethernet1/19, Ethernet1/20]
          - ip_address: 192.168.10.204
            ports: [Ethernet1/19, Ethernet1/20]
        deploy: true
      # All other Networks will be deleted from both parent and child fabrics

# ---------------------------------------------------------------------------
# STATE: DELETED - Delete Networks from Parent and all Child Fabrics
# ---------------------------------------------------------------------------

- name: MSD DELETE | Delete a Network from the Parent and all associated Child fabrics
  cisco.dcnm.dcnm_network:
    fabric: vxlan-parent-fabric
    state: deleted
    config:
      - net_name: ansible-net-msd-1
      # The 'child_fabric_config' parameter is ignored for 'deleted' state.

- name: MSD DELETE | Delete multiple Networks from Parent and Child fabrics
  cisco.dcnm.dcnm_network:
    fabric: vxlan-parent-fabric
    state: deleted
    config:
      - net_name: ansible-net-msd-1
      - net_name: ansible-net-msd-2
      - net_name: ansible-net-advanced

- name: MSD DELETE | Delete all Networks from the Parent and all associated Child fabrics
  cisco.dcnm.dcnm_network:
    fabric: vxlan-parent-fabric
    state: deleted

# ---------------------------------------------------------------------------
# STATE: QUERY - Query Networks
# ---------------------------------------------------------------------------

- name: MSD QUERY | Query specific Networks on the Parent MSD fabric
  cisco.dcnm.dcnm_network:
    fabric: vxlan-parent-fabric
    state: query
    config:
      - net_name: ansible-net-msd-1
      - net_name: ansible-net-msd-2
      # The query will return the Network's configuration on the parent
      # and its attachments on all associated child fabrics.

- name: MSD QUERY | Query all Networks on the Parent MSD fabric
  cisco.dcnm.dcnm_network:
    fabric: vxlan-parent-fabric
    state: query
    # No config specified - returns all Networks

- name: MSD QUERY | Query specific Networks on the Child MSD fabric
  cisco.dcnm.dcnm_network:
    fabric: vxlan-child-fabric1
    state: query
    config:
      - net_name: ansible-net-msd-1
      - net_name: ansible-net-msd-2
      # The query will return the Network's configuration on the child
      # and its attachments.

- name: MSD QUERY | Query all Networks on the Child MSD fabric
  cisco.dcnm.dcnm_network:
    fabric: vxlan-child-fabric1
    state: query
    # No config specified - returns all Networks on the child.

- name: MSD QUERY | Query specific Networks on Parent & Child fabric
  cisco.dcnm.dcnm_network:
    fabric: vxlan-parent-fabric
    state: query
    config:
      - net_name: ansible-net-msd-1
        child_fabric_config:
          - fabric: vxlan-child-fabric1
      - net_name: ansible-net-msd-2
        child_fabric_config:
          - fabric: vxlan-child-fabric2
      # The query will return the Network's configuration on the parent and the
      # configuration on the specified childs and its attachments at
      # the parent and child level respectively.
"""

import copy
import inspect
import json
import logging
import re
import time

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.cisco.dcnm.plugins.module_utils.network.dcnm.dcnm import (
    dcnm_get_bulk_api_support,
    dcnm_get_ip_addr_info,
    dcnm_get_url,
    dcnm_send,
    get_nd_fabric_details,
    get_nd_fabric_inventory_details,
    get_ip_sn_dict,
    get_ip_sn_fabric_dict,
    has_partial_dhcp_config,
    validate_list_of_dicts,
    sanitize_lan_attach_list
)
from ..module_utils.common.log_v2 import Log


class DcnmNetwork:

    BULK_GET_HAVE_NETWORK_THRESHOLD = 5
    IPV4_ACL_IN_PATCH_VERSION = "4.3.1.0175006011"
    IPV4_ACL_IN_MIN_ND_VERSION = (4, 4, 1)
    # The template declares IPV4_ACL_IN, but the network REST API persists
    # the effective value under inboundIpv4Acl.
    IPV4_ACL_IN_TEMPLATE_KEY = "inboundIpv4Acl"
    IPV4_ACL_IN_LEGACY_TEMPLATE_KEY = "IPV4_ACL_IN"
    # PVLAN network types as NDFC returns them in the top-level "type" field.
    PVLAN_TYPES = {"primary": "Primary", "isolated": "Isolated", "community": "Community"}
    PVLAN_SECONDARY_TEMPLATE = "Pvlan_Secondary_Network"
    # Port names measured on PVLAN attachments: Ethernet ports and port-channels, including the per-peer
    # port-channel of a vPC. A vPC is attached by naming each peer's port-channel.
    PVLAN_PORT_NAME = re.compile(r"^(Ethernet\d+(/\d+){1,2}|Port-channel\d+)$")
    PVLAN_INPUT_KEYS = ("pvlan_type", "pvlan_primary")
    # States of a row with isLanAttached false whose removal is saved but not
    # deployed. Such a row keeps its configuration on the switch, also after a
    # config-preview turns PENDING into OUT-OF-SYNC.
    PVLAN_SAVED_REMOVAL_STATES = ("PENDING", "OUT-OF-SYNC", "FAILED")
    # Playbook keys that Pvlan_Secondary_Network does not declare. Omitted,
    # null, "" and false all mean "not set".
    PVLAN_SECONDARY_FORBIDDEN_KEYS = (
        "gw_ip_subnet", "gw_ipv6_subnet", "secondary_ip_gw1", "secondary_ip_gw2", "secondary_ip_gw3",
        "secondary_ip_gw4", "dhcp_srvr1_ip", "dhcp_srvr2_ip", "dhcp_srvr3_ip", "dhcp_srvr1_vrf",
        "dhcp_srvr2_vrf", "dhcp_srvr3_vrf", "dhcp_servers", "dhcp_loopback_id", "mtu_l3intf", "int_desc",
        "routing_tag", "ipv4_acl_in", "intfvlan_nf_monitor", "vlan_nf_monitor", "arp_suppress", "trm_enable",
        "l3gw_on_border", "netflow_enable", "xconnect",
    )

    dcnm_network_paths = {
        11: {
            "GET_VRF": "/rest/top-down/fabrics/{}/vrfs",
            "GET_VRF_NET": "/rest/top-down/fabrics/{}/networks?vrf-name={}",
            "GET_NET_ATTACH": "/rest/top-down/fabrics/{}/networks/attachments?network-names={}",
            # Single-switch request: the ?serialNumber= form returns HTTP 500 on ND when the
            # switch has a policy group attached.
            "GET_SWITCH_POLICIES": "/rest/control/policies/switches/{}",
            "GET_NET_ID": "/rest/managed-pool/fabrics/{}/segments/ids",
            "GET_NET": "/rest/top-down/fabrics/{}/networks",
            "GET_NET_NAME": "/rest/top-down/fabrics/{}/networks/{}",
            "GET_NET_BULK": "/rest/top-down/bulk-create/networks",
            "GET_VLAN": "/rest/resource-manager/vlan/{}?vlanUsageType=TOP_DOWN_NETWORK_VLAN",
            "GET_NET_STATUS": "/rest/top-down/fabrics/{}/networks/{}/status",
            "GET_NET_SWITCH_DEPLOY": "/rest/top-down/fabrics/networks/deploy",
            "GET_NET_SWITCH_DEPLOY_ONEMANAGE": "/onemanage/rest/top-down/networks/deploy",
            "GET_NET_SWITCH_CONFIG_DEPLOY": "/rest/control/fabrics/{}/config-deploy/{}?forceShowRun=false",
        },
        12: {
            "GET_VRF": "/appcenter/cisco/ndfc/api/v1/lan-fabric/rest/top-down/fabrics/{}/vrfs",
            "GET_VRF_NET": "/appcenter/cisco/ndfc/api/v1/lan-fabric/rest/top-down/fabrics/{}/networks?vrf-name={}",
            "GET_NET_ATTACH": "/appcenter/cisco/ndfc/api/v1/lan-fabric/rest/top-down/fabrics/{}/networks/attachments?network-names={}",
            # Single-switch request: the ?serialNumber= form returns HTTP 500 on ND when the
            # switch has a policy group attached.
            "GET_SWITCH_POLICIES": "/appcenter/cisco/ndfc/api/v1/lan-fabric/rest/control/policies/switches/{}",
            "GET_NET_ID": "/appcenter/cisco/ndfc/api/v1/lan-fabric/rest/top-down/fabrics/{}/netinfo",
            "GET_NET": "/appcenter/cisco/ndfc/api/v1/lan-fabric/rest/top-down/fabrics/{}/networks",
            "GET_NET_NAME": "/appcenter/cisco/ndfc/api/v1/lan-fabric/rest/top-down/fabrics/{}/networks/{}",
            "GET_NET_BULK": "/appcenter/cisco/ndfc/api/v1/lan-fabric/rest/top-down/bulk-create/networks",
            "UPDATE_NET_BULK": "/appcenter/cisco/ndfc/api/v1/lan-fabric/rest/top-down/v2/bulk-update/networks",
            "GET_VLAN": "/appcenter/cisco/ndfc/api/v1/lan-fabric/rest/resource-manager/vlan/{}?vlanUsageType=TOP_DOWN_NETWORK_VLAN",
            "GET_NET_STATUS": "/appcenter/cisco/ndfc/api/v1/lan-fabric/rest/top-down/fabrics/{}/networks/{}/status",
            "GET_NET_SWITCH_DEPLOY": "/appcenter/cisco/ndfc/api/v1/lan-fabric/rest/top-down/networks/deploy",
            "GET_NET_SWITCH_DEPLOY_ONEMANAGE": "/onemanage/appcenter/cisco/ndfc/api/v1/onemanage/top-down/networks/deploy",
            "GET_NET_SWITCH_CONFIG_DEPLOY": "/appcenter/cisco/ndfc/api/v1/lan-fabric/rest/control/fabrics/{}/config-deploy/{}?forceShowRun=false",
        },
    }

    def __init__(self, module):
        self.class_name = self.__class__.__name__

        self.log = logging.getLogger(f"dcnm.{self.class_name}")

        self.module = module
        self.params = module.params
        self.patch_version = module.params.get("patch_version")

        msg = "self.params: "
        msg += f"{json.dumps(self.params, indent=4, sort_keys=True)}"
        self.log.debug(msg)

        self.fabric = module.params["fabric"]
        self.config = copy.deepcopy(module.params.get("config"))
        self.check_mode = False
        self.have_create = []
        self.want_create = []
        self.want_create_names = set()
        self.diff_create = []
        self.diff_create_update = []
        # This variable is created specifically to hold all the create payloads which are missing a
        # networkId. These payloads are sent to ND out of band (basically in the get_diff_merge())
        # We lose diffs for these without this variable. The content stored here will be helpful for
        # cases like "check_mode" and to print diffs[] in the output of each task.
        self.diff_create_quick = []
        self.have_attach = []
        # O(1) lookup dict populated by get_have()
        self.have_attach_by_name = {}
        self.want_attach = []
        self.diff_attach = []
        self.validated = []
        # diff_detach is to list all attachments of a network being deleted, especially for state: OVERRIDDEN
        # The diff_detach and delete operations have to happen before create+attach+deploy for networks being created.
        # This is specifically to address cases where VLAN from a network which is being deleted is used for another
        # network. Without this additional logic, the create+attach+deploy go out first and complain the VLAN is already
        # in use.
        self.diff_detach = []
        self.have_deploy = {}
        self.want_deploy = {}
        self.diff_deploy = {}
        self.diff_undeploy = {}
        self.diff_delete = {}
        self.diff_input_format = []
        self.query = []
        self.deployment_states = {}
        self.deploy_mode = module.params.get("deploy_mode", "switch")
        self.network_to_sns = {}
        self.deploy_payload = {}
        # Centralized map tracking network-to-serial attachments
        # Format: {network_name: set(serial_numbers)}
        self.network_sn_attach_map = {}
        # Centralized map tracking network-to-serial detachments for undeploy operations
        # Format: {network_name: set(serial_numbers)}
        self.network_sn_detach_map = {}

        # Get fabric details from parameter (set by action plugin) - MUST be done before inventory call
        fabric_details = module.params.get("_fabric_details")

        # Store fabric_details as instance variable for later use
        self.fabric_details = fabric_details

        # Get ND version from action plugin (similar to dcnm_vrf)
        # The action plugin must provide nd_version in fabric_details
        action_nd_version = None
        if self.fabric_details and isinstance(self.fabric_details, dict):
            action_nd_version = self.fabric_details.get("nd_version")

        if action_nd_version:
            self.dcnm_version = action_nd_version
            msg = f"ND version from action plugin: {self.dcnm_version}"
            self.log.debug(msg)
        else:
            # Fail if nd_version is not provided by action plugin
            msg = "ND version not provided by action plugin. The '_fabric_details' parameter with 'nd_version' is required."
            self.module.fail_json(msg=msg)

        msg = f"self.dcnm_version: {self.dcnm_version}"
        self.log.debug(msg)

        # Reuse the exact version obtained by the action plugin instead of
        # issuing a second controller request from the module.
        self.ndfc_version = self.fabric_details.get("ndfc_version")

        # Check for bulk API support
        self.has_bulk_api = dcnm_get_bulk_api_support(self.module)
        msg = f"Bulk API support detected: {self.has_bulk_api}"
        self.log.debug(msg)

        self.inventory_data = get_nd_fabric_inventory_details(self.module, self.dcnm_version, self.fabric, self.fabric_details)

        msg = "self.inventory_data: "
        msg += f"{json.dumps(self.inventory_data, indent=4, sort_keys=True)}"
        self.log.debug(msg)

        self.ip_sn, self.hn_sn = get_ip_sn_dict(self.inventory_data)
        self.logical_name_inventory = {}
        for switch_details in self.inventory_data.values():
            logical_name = switch_details.get("logicalName")
            if logical_name:
                self.logical_name_inventory[logical_name.lower()] = switch_details

        self.ip_fab, self.sn_fab = get_ip_sn_fabric_dict(self.inventory_data)
        # Use get_nd_fabric_details for ND/multicluster support (handles proxy paths for child fabrics)
        self.fabric_det = get_nd_fabric_details(module, self.dcnm_version, self.fabric, self.fabric_details)

        msg = "self.fabric_det: "
        msg += f"{json.dumps(self.fabric_det, indent=4, sort_keys=True)}"
        self.log.debug(msg)

        self.is_ms_fabric = True if self.fabric_det.get("fabricType") == "MFD" else False
        if self.dcnm_version > 12:
            self.paths = self.dcnm_network_paths[12]
        else:
            self.paths = self.dcnm_network_paths[self.dcnm_version]

        # Extract fabric_type from fabric_details
        # Note: fabric_details was already retrieved and stored as self.fabric_details earlier
        if self.fabric_details and isinstance(self.fabric_details, dict):
            self.fabric_type = self.fabric_details.get("fabric_type")
            self.cluster_name = self.fabric_details.get("cluster_name", "")
        else:
            # Fail if fabric_details not provided
            self.module.fail_json(msg="Fabric type detection failed. The '_fabric_details' parameter is required but was not provided by the action plugin.")

        if self.fabric_type is None:
            self.module.fail_json(msg="Could not determine fabric type from _fabric_details. Please ensure the action plugin is functioning correctly.")

        # Modify paths based on fabric type for MFD (multicluster) fabrics
        if self.fabric_type == "multicluster_child":
            # For multicluster child fabrics, prepend proxy path based on ND version
            # Version >= 12.4 uses /fedproxy/, < 12.4 uses /onepath/ (similar to dcnm_vrf)
            if self.dcnm_version >= 12.4:
                proxy = "/fedproxy/"
            else:
                proxy = "/onepath/"
            self.module.warn(f"multicluster_child proxy path: {proxy} (version: {self.dcnm_version}, cluster: {self.cluster_name})")
            for path_key in self.paths:
                self.paths[path_key] = proxy + self.cluster_name + self.paths[path_key]
        elif self.fabric_type == "multicluster_parent":
            # For multicluster parent fabrics - ALL versions:
            # 1. Replace "lan-fabric/rest" with "onemanage" (middle replacement) - applies to ALL versions
            # 2. Prepend "/onemanage" proxy - applies to ALL versions
            proxy = "/onemanage"
            for path_key in self.paths:
                if path_key == "GET_NET_SWITCH_DEPLOY":
                    # Use the dedicated onemanage deploy endpoint
                    self.paths[path_key] = self.paths["GET_NET_SWITCH_DEPLOY_ONEMANAGE"]
                elif path_key == "GET_NET_SWITCH_CONFIG_DEPLOY":
                    self.paths[path_key] = proxy + self.paths[path_key.replace("lan-fabric/rest/control", "onemanage")]
                else:
                    # Always replace lan-fabric/rest with onemanage AND prepend /onemanage for ALL versions
                    self.paths[path_key] = proxy + self.paths[path_key].replace("lan-fabric/rest", "onemanage")

        self.check_extra_params = True

        self.result = dict(changed=False, diff=[], response=[], warnings=[])

        self.failed_to_rollback = False
        self.WAIT_TIME_FOR_DELETE_LOOP = 5  # in seconds

        # PVLAN state, set by pvlan_prepare() when the request involves a PVLAN network.
        self.pvlan_request = False
        self.pvlan_index = {}
        self.pvlan_have_raw = {}
        self.pvlan_keep = {}
        self.pvlan_want_serials = {}
        self.pvlan_removals = {}
        self.pvlan_deployed = set()
        self.pvlan_redetached = set()
        # (networkName, serial) -> (isLanAttached, lanAttachState) as read by get_have().
        self.have_attach_state = {}

    def get_no_deploy_net_names(self):
        """Return names whose first playbook entry sets deploy: false."""
        config_by_name = {}
        for cfg in self.config or []:
            config_by_name.setdefault(cfg["net_name"], cfg)
        return {name for name, cfg in config_by_name.items() if cfg.get("deploy") is False}

    @staticmethod
    def merge_port_lists(port_lists):
        """
        Merge comma-separated interface lists while preserving first-seen order.
        """

        merged_ports = []
        for port_list in port_lists:
            if not port_list:
                continue
            for port in port_list.split(","):
                port = port.strip()
                if port and port not in merged_ports:
                    merged_ports.append(port)
        return ",".join(merged_ports)

    @staticmethod
    def get_secondary_gws_template_config(template_conf):
        """
        Build NDFC's aggregate secondary gateway template value from secondaryGW1-4.
        """

        secondary_gws = []
        for key in ["secondaryGW1", "secondaryGW2", "secondaryGW3", "secondaryGW4"]:
            secondary_gw = template_conf.get(key, "")
            if secondary_gw is None:
                secondary_gw = ""
            if secondary_gw != "":
                secondary_gws.append({"gatewayIpAddress": secondary_gw})

        return json.dumps({"secondaryGWs": secondary_gws}, separators=(",", ":"))

    # Accept normalized major.minor.maintenance versions with an optional build.
    _NDFC_VERSION_CANONICAL_RE = re.compile(r"[0-9]+(?:\.[0-9]+){2,3}")

    def _parse_ndfc_version_components(self):
        """Return the NDFC version as numbers, or None if it is invalid."""

        version = getattr(self, "ndfc_version", None)
        if not isinstance(version, str) or not version:
            return None

        if self._NDFC_VERSION_CANONICAL_RE.fullmatch(version):
            return tuple(int(part) for part in version.split("."))

        return None

    def secondary_gws_capability(self):
        """Return how this NDFC version handles secondaryGWs."""

        components = self._parse_ndfc_version_components()
        if components is None:
            return "unknown"

        boundary = (12, 2, 3)
        current = components[:3]
        if current < boundary:
            return "legacy"
        if current > boundary:
            return "aggregate"

        # current == boundary: the 12.2.3 build number is required to decide.
        if len(components) < 4:
            return "unknown"
        return "aggregate" if components[3] >= 70 else "legacy"

    def _validate_remote_secondary_gws_representable(self, raw_aggregate, gw_values, template_conf):
        """Reject controller data that cannot fit in four gateway fields."""

        network_name = template_conf.get("networkName", "")

        if raw_aggregate in (None, ""):
            self.module.fail_json(
                msg=f"Network '{network_name}': remote secondaryGWs is present but null/empty, "
                "which is not a valid encoding (the valid empty aggregate is the JSON string "
                "'{\"secondaryGWs\":[]}'); cannot be safely represented."
            )
            return

        try:
            parsed = json.loads(raw_aggregate)
        except (TypeError, ValueError):
            self.module.fail_json(
                msg=f"Network '{network_name}': remote secondaryGWs is not valid JSON and cannot be safely represented."
            )
            return

        entries = parsed.get("secondaryGWs") if isinstance(parsed, dict) else None
        if not isinstance(entries, list):
            self.module.fail_json(
                msg=f"Network '{network_name}': remote secondaryGWs is malformed (expected a 'secondaryGWs' list)."
            )
            return

        unexpected_top_level_keys = sorted(set(parsed.keys()) - {"secondaryGWs"})
        if unexpected_top_level_keys:
            self.module.fail_json(
                msg=f"Network '{network_name}': remote secondaryGWs has unexpected top-level "
                f"key(s) {unexpected_top_level_keys}; only 'secondaryGWs' is representable "
                "and cannot be safely preserved or silently discarded."
            )
            return

        if len(entries) > 4:
            self.module.fail_json(
                msg=f"Network '{network_name}': remote secondaryGWs has {len(entries)} entries; "
                "only four are representable by this module."
            )
            return

        remote_ips = []
        for entry in entries:
            if not isinstance(entry, dict):
                self.module.fail_json(
                    msg=f"Network '{network_name}': remote secondaryGWs contains an entry that is not "
                    "an object and cannot be safely represented."
                )
                return
            unexpected_entry_keys = sorted(set(entry.keys()) - {"gatewayIpAddress"})
            if unexpected_entry_keys:
                self.module.fail_json(
                    msg=f"Network '{network_name}': remote secondaryGWs contains an entry with "
                    f"unexpected key(s) {unexpected_entry_keys}; only 'gatewayIpAddress' is "
                    "representable and cannot be safely preserved or silently discarded."
                )
                return
            gateway_ip = entry.get("gatewayIpAddress")
            if not isinstance(gateway_ip, str) or not gateway_ip:
                self.module.fail_json(
                    msg=f"Network '{network_name}': remote secondaryGWs contains an entry with a "
                    "non-string or empty 'gatewayIpAddress' and cannot be safely represented."
                )
                return
            remote_ips.append(gateway_ip)

        expected_ips = [value for value in gw_values if value]
        if remote_ips != expected_ips:
            self.module.fail_json(
                msg=f"Network '{network_name}': remote secondaryGWs {remote_ips} contradicts the "
                f"populated legacy secondaryGW1-4 slots {expected_ips}; refusing to silently "
                "truncate or reindex brownfield state."
            )
            return

    def apply_secondary_gws_compat(self, template_conf, validate_remote=False, defer_prefix_fail_closed=False):
        """Validate and set secondaryGWs based on the NDFC version."""

        raw_aggregate = template_conf.get("secondaryGWs")
        gw_values = [template_conf.get(f"secondaryGW{index}") or "" for index in range(1, 5)]

        if validate_remote:
            self._validate_remote_secondary_gws_representable(raw_aggregate, gw_values, template_conf)

        capability = self.secondary_gws_capability()

        if capability == "legacy":
            template_conf.pop("secondaryGWs", None)
            return

        if capability == "unknown":
            template_conf.pop("secondaryGWs", None)
            if any(gw_values):
                network_name = template_conf.get("networkName", "")
                self.module.fail_json(
                    msg=f"Network '{network_name}': cannot determine secondaryGWs aggregate support "
                    f"for NDFC version {self.ndfc_version!r} while secondary_ip_gw1-4 are populated; "
                    "refusing to guess. Confirm the controller version or omit all four secondary "
                    "gateways."
                )
            return

        # The compact aggregate loses slot positions, so gaps would be reindexed.
        if not self._is_contiguous_secondary_gw_prefix(gw_values):
            template_conf.pop("secondaryGWs", None)
            if defer_prefix_fail_closed:
                return
            network_name = template_conf.get("networkName", "")
            self.module.fail_json(
                msg=f"Network '{network_name}': secondaryGW1-4 {gw_values} is not a contiguous "
                "prefix. The compact secondaryGWs aggregate can only safely represent a "
                "contiguous prefix (GW1, GW1+GW2, GW1+GW2+GW3, or all four); once a slot is "
                "empty, every higher slot must also be empty. Specify the gateways in "
                "contiguous slot order or omit the higher slots."
            )
            return

        template_conf["secondaryGWs"] = self.get_secondary_gws_template_config(template_conf)

    @staticmethod
    def _is_contiguous_secondary_gw_prefix(gw_values):
        """Return whether gateway slots are filled from GW1 without gaps."""

        seen_empty = False
        for value in gw_values:
            if not value:
                seen_empty = True
            elif seen_empty:
                return False
        return True

    @staticmethod
    def _torports_comparison_key(torports):
        normalized = []
        for torport in torports:
            switch_name = str(torport.get("switch") or "")
            ports = torport.get("torPorts") or ""
            port_values = ports.split(",") if isinstance(ports, str) else ports
            normalized_ports = tuple(sorted(port.strip() for port in port_values if port.strip()))
            normalized.append((switch_name, normalized_ports))
        return tuple(sorted(normalized))

    def normalize_vpc_torports(self, networks):
        """
        NDFC reflects TOR attachments on both VPC peers even when the playbook
        only models them on one peer. Mirror one-sided TOR intent across the
        peer pair before diffing so merged/replaced are evaluated consistently.
        """

        if not networks:
            return

        networks_by_serial = {network.get("serialNumber"): network for network in networks}

        for network in networks:
            serial = network.get("serialNumber")
            if not serial:
                continue

            ip_address = next((ip for ip, ser in self.ip_sn.items() if ser == serial), None)
            if not ip_address:
                continue

            switch_details = self.inventory_data.get(ip_address, {})
            if not switch_details.get("isVpcConfigured"):
                continue

            peer_serial = switch_details.get("peerSerialNumber")
            if not peer_serial:
                continue

            peer_network = networks_by_serial.get(peer_serial)
            if not peer_network:
                continue

            network_torports = network.get("torports") or []
            peer_torports = peer_network.get("torports") or []

            if network_torports and not peer_torports:
                peer_network["torports"] = copy.deepcopy(network_torports)
            elif peer_torports and not network_torports:
                network["torports"] = copy.deepcopy(peer_torports)
            elif self._torports_comparison_key(network_torports) != self._torports_comparison_key(peer_torports):
                peer_ip_address = next((ip for ip, ser in self.ip_sn.items() if ser == peer_serial), peer_serial)
                network_name = network.get("networkName", "unknown")
                msg = (
                    f"Invalid tor_ports configuration for network {network_name}: vPC peers {ip_address} and "
                    f"{peer_ip_address} have different ToR intent. Configure identical ToR switches and ports on "
                    "both leaf attachments, or specify tor_ports on only one peer."
                )
                self.module.fail_json(msg=msg)

    @staticmethod
    def torports_to_payload_string(torports):
        if not torports:
            return ""

        if isinstance(torports, str):
            return torports

        torconfig_list = []
        if isinstance(torports, list):
            for torport in torports:
                if isinstance(torport, dict):
                    switch_name = torport.get("switch")
                    ports = torport.get("torPorts", "")
                    if switch_name:
                        torconfig_list.append(f"{switch_name}({ports})")
                    continue
                if torport:
                    torconfig_list.append(str(torport))
            return " ".join(torconfig_list)

        return str(torports)

    def get_attachment_torports_string(self, attachment):
        for key in ("torPorts", "torports", "tor_ports"):
            if key in attachment:
                return self.torports_to_payload_string(attachment.get(key))
        return ""

    def normalize_attachment_torports_for_payload(self, attachment):
        torports = self.get_attachment_torports_string(attachment)

        if "torports" in attachment:
            del attachment["torports"]
        if "tor_ports" in attachment:
            del attachment["tor_ports"]

        if torports or "torPorts" in attachment:
            attachment["torPorts"] = torports

    def get_attachment_tor_serials(self, attachment):
        """Resolve ToR switch names in an attachment to inventory serials."""
        torports = self.get_attachment_torports_string(attachment)
        if not torports:
            return set()

        serials = set()
        inventory = getattr(self, "logical_name_inventory", {})
        for switch_name in re.findall(r"([^\s(]+)\([^)]*\)", torports):
            switch_details = inventory.get(switch_name.lower(), {})
            serial = switch_details.get("serialNumber")
            if serial:
                serials.add(serial)
            else:
                self.log.debug(
                    "Unable to resolve ToR switch %s from attachment inventory",
                    switch_name,
                )
        return serials

    def diff_for_attach_deploy(self, want_a, have_a, replace=False, network_vlan=0):
        caller = inspect.stack()[1][3]

        msg = "ENTERED. "
        msg += f"caller: {caller}. "
        msg += f"replace == {replace}"
        self.log.debug(msg)

        attach_list = []

        if not want_a:
            return attach_list

        working_have_a = copy.deepcopy(have_a) if have_a else []
        original_have_a = copy.deepcopy(have_a) if have_a else []

        dep_net = False
        for want in want_a:
            found = False
            if working_have_a:
                for have in working_have_a:
                    if want["serialNumber"] == have["serialNumber"] and want["networkName"] == have["networkName"]:
                        found = True

                        # Merge instanceValues so playbook-driven keys (sviEnabled) override
                        # while NDFC-managed keys (isVPC, isActive) are preserved from have.
                        want_inst_raw = want.get("instanceValues") or ""
                        have_inst_raw = have.get("instanceValues") or ""
                        want_inst = json.loads(want_inst_raw) if want_inst_raw else {}
                        have_inst = json.loads(have_inst_raw) if have_inst_raw else {}
                        svi_supplied = bool(want.get("_svi_supplied"))
                        # Under merged, an omitted svi_enabled must preserve have's value
                        # even when the payload requires a sviEnabled key: drop want's
                        # default sviEnabled from the merge so have wins.
                        if not svi_supplied and not replace:
                            want_inst_for_merge = {k: v for k, v in want_inst.items() if k != "sviEnabled"}
                        else:
                            want_inst_for_merge = want_inst
                        merged_inst = dict(have_inst)
                        merged_inst.update(want_inst_for_merge)
                        want["instanceValues"] = json.dumps(merged_inst) if merged_inst else ""
                        if svi_supplied or replace:
                            svi_changed = want_inst.get("sviEnabled") != have_inst.get("sviEnabled")
                        else:
                            svi_changed = False

                        if want.get("isAttached") is not None:
                            if bool(have["isAttached"]) and bool(want["isAttached"]):
                                torports_configured = False

                                # Handle tor ports first if configured.
                                if want.get("torports"):
                                    torconfig_list = []
                                    for tor_w in want["torports"]:
                                        torports_present = False
                                        if have.get("torports"):
                                            for tor_h in have["torports"]:
                                                if tor_w["switch"] == tor_h["switch"]:
                                                    torports_present = True
                                                    h_tor_ports = tor_h["torPorts"].split(",") if tor_h["torPorts"] else []
                                                    w_tor_ports = tor_w["torPorts"].split(",") if tor_w["torPorts"] else []

                                                    if replace:
                                                        merged_tor_ports = w_tor_ports
                                                    else:
                                                        merged_tor_ports = self.merge_port_lists(
                                                            [tor_w.get("torPorts", ""), tor_h.get("torPorts", "")]
                                                        )
                                                        merged_tor_ports = (
                                                            merged_tor_ports.split(",") if merged_tor_ports else []
                                                        )

                                                    torconfig = tor_w["switch"] + "(" + ",".join(merged_tor_ports) + ")"
                                                    torconfig_list.append(torconfig)
                                                    # Update torports_configured to True. If there is no other config change for attach
                                                    # We will still append this attach to attach_list as there is tor port change
                                                    if sorted(merged_tor_ports) != sorted(h_tor_ports):
                                                        torports_configured = True

                                        if not torports_present:
                                            torconfig = tor_w["switch"] + "(" + tor_w["torPorts"] + ")"
                                            torconfig_list.append(torconfig)
                                            # Update torports_configured to True. If there is no other config change for attach
                                            # We will still append this attach to attach_list as there is tor port change
                                            torports_configured = True

                                    want.update({"torPorts": " ".join(torconfig_list)})

                                    if have.get("torports"):
                                        del have["torports"]

                                elif have.get("torports"):
                                    if replace:
                                        # There are tor ports configured, but it has to be removed as want tor ports are not present
                                        # and state is replaced/overridden. Update torports_configured to True to remove tor ports
                                        want.update({"torPorts": ""})
                                        torports_configured = True

                                    else:
                                        # Dont update torports_configured to True.
                                        # If at all there is any other config change, this attach to will be appended attach_list there
                                        torconfig_list = []
                                        for tor_h in have.get("torports"):
                                            torconfig_list.append(tor_h["switch"] + "(" + tor_h["torPorts"] + ")")
                                        want.update({"torPorts": " ".join(torconfig_list)})

                                    del have["torports"]

                                if want.get("torports"):
                                    del want["torports"]

                                h_sw_ports = have["switchPorts"].split(",") if have["switchPorts"] else []
                                w_sw_ports = want["switchPorts"].split(",") if want["switchPorts"] else []

                                want_vlan = int(want.get("vlan") or 0)
                                have_vlan = int(have.get("vlan") or 0)

                                if not replace and want_vlan == 0 and have_vlan:
                                    want_vlan = have_vlan
                                    want["vlan"] = have_vlan
                                elif replace and want_vlan == 0 and network_vlan:
                                    want_vlan = int(network_vlan)
                                    want["vlan"] = int(network_vlan)

                                vlan_changed = want_vlan != have_vlan

                                if not replace and want.get("freeformConfig") is None and have.get("freeformConfig"):
                                    want["freeformConfig"] = have.get("freeformConfig")

                                if want.get("freeformConfig") is None:
                                    want["freeformConfig"] = ""

                                freeform_changed = want.get("freeformConfig", "") != (have.get("freeformConfig") or "")

                                any_non_port_change = torports_configured or svi_changed or vlan_changed or freeform_changed

                                if sorted(h_sw_ports) != sorted(w_sw_ports):
                                    atch_sw_ports = list(set(w_sw_ports) - set(h_sw_ports))

                                    if replace:
                                        dtach_sw_ports = list(set(h_sw_ports) - set(w_sw_ports))

                                        if not atch_sw_ports and not dtach_sw_ports:
                                            if any_non_port_change:
                                                del want["isAttached"]
                                                attach_list.append(want)
                                                if bool(want["is_deploy"]):
                                                    dep_net = True

                                            continue

                                        want.update({"switchPorts": (",".join(atch_sw_ports) if atch_sw_ports else "")})
                                        want.update({"detachSwitchPorts": (",".join(dtach_sw_ports) if dtach_sw_ports else "")})

                                        del want["isAttached"]
                                        attach_list.append(want)
                                        if bool(want["is_deploy"]):
                                            dep_net = True
                                        continue

                                    if not atch_sw_ports:
                                        if any_non_port_change:
                                            del want["isAttached"]
                                            attach_list.append(want)
                                            if bool(want["is_deploy"]):
                                                dep_net = True

                                        continue
                                    else:
                                        want.update({"switchPorts": ",".join(atch_sw_ports)})

                                    del want["isAttached"]
                                    attach_list.append(want)
                                    if bool(want["is_deploy"]):
                                        dep_net = True
                                    continue

                                elif any_non_port_change:
                                    del want["isAttached"]
                                    attach_list.append(want)
                                    if bool(want["is_deploy"]):
                                        dep_net = True
                                    continue

                            if bool(have["isAttached"]) is not bool(want["isAttached"]):
                                # When the attachment is to be detached and undeployed, ignore any changes
                                # to the attach section in the want(i.e in the playbook).

                                if not bool(want["isAttached"]):
                                    del have["isAttached"]
                                    have.update({"deployment": False})
                                    attach_list.append(have)
                                    if bool(want["is_deploy"]):
                                        dep_net = True
                                    continue
                                del want["isAttached"]
                                if want.get("torports"):
                                    torconfig_list = []
                                    for tor_w in want["torports"]:
                                        torconfig_list.append(tor_w["switch"] + "(" + tor_w["torPorts"] + ")")
                                    want.update({"torPorts": " ".join(torconfig_list)})
                                    del want["torports"]
                                want.update({"deployment": True})
                                attach_list.append(want)
                                if bool(want["is_deploy"]):
                                    dep_net = True
                                continue

                        if bool(have["deployment"]) is not bool(want["deployment"]):
                            # We hit this section when attachment is successful, but, deployment is stuck in PENDING or
                            # OUT-OF-SYNC. In such cases, we just add the object to deploy list only. have['deployment']
                            # is set to False when deployment is PENDING or OUT-OF-SYNC - ref - get_have()
                            if bool(want["is_deploy"]):
                                dep_net = True

                        if bool(want.get("is_deploy")) is not bool(have.get("is_deploy")):
                            if bool(want.get("is_deploy")):
                                dep_net = True

            if not found:
                if bool(want["isAttached"]):
                    if want.get("torports"):
                        torconfig_list = []
                        for tor_w in want["torports"]:
                            torconfig_list.append(tor_w["switch"] + "(" + tor_w["torPorts"] + ")")
                        want.update({"torPorts": " ".join(torconfig_list)})
                    del want["torports"]
                    del want["isAttached"]
                    want["deployment"] = True
                    if want.get("freeformConfig") is None:
                        want["freeformConfig"] = ""
                    attach_list.append(want)
                    if bool(want["is_deploy"]):
                        dep_net = True

        for attach in attach_list[:]:
            for ip, ser in self.ip_sn.items():
                if ser == attach["serialNumber"]:
                    ip_addr = ip
                    break
            is_vpc = self.inventory_data[ip_addr].get("isVpcConfigured")
            if is_vpc is True:
                peer_found = False
                peer_ser = self.inventory_data[ip_addr].get("peerSerialNumber")
                for attch in attach_list:
                    if peer_ser == attch["serialNumber"]:
                        peer_found = True
                if not peer_found:
                    for hav in original_have_a:
                        if hav["serialNumber"] == peer_ser:
                            havtoattach = copy.deepcopy(hav)
                            havtoattach.update({"switchPorts": ""})
                            del havtoattach["isAttached"]
                            havtoattach["deployment"] = True
                            attach_list.append(havtoattach)
                            break

        # self.module.fail_json(msg="attach done")

        return attach_list, dep_net

    def update_attach_params(self, attach, net_name, deploy):
        caller = inspect.stack()[1][3]

        msg = "ENTERED. "
        msg += f"caller: {caller}. "
        self.log.debug(msg)

        torlist = []
        if not attach:
            return {}

        serial = ""
        attach["ip_address"] = dcnm_get_ip_addr_info(self.module, attach["ip_address"], None, None)
        for ip, ser in self.ip_sn.items():
            if ip == attach["ip_address"]:
                serial = ser

        if not serial:
            self.module.fail_json(msg="Fabric: {0} does not have the switch: {1}".format(self.fabric, attach["ip_address"]))

        role = self.inventory_data[attach["ip_address"]].get("switchRole")
        if role.lower() == "spine" or role.lower() == "super spine":
            msg = "Networks cannot be attached to switch {0} with role {1}".format(attach["ip_address"], role)
            self.module.fail_json(msg=msg)

        attach.update({"fabric": self.fabric})
        attach.update({"networkName": net_name})
        attach.update({"displayName": net_name})
        attach.update({"serialNumber": serial})
        attach.update({"switchPorts": ",".join(attach["ports"])})
        attach.update({"detachSwitchPorts": ""})  # Is this supported??Need to handle correct
        attach.update({"vlan": attach.get("vlan_id") or 0})     # Use attachment vlan_id if provided; None/omitted -> 0
        attach.update({"dot1QVlan": 0})
        attach.update({"untagged": False})
        # This flag is not to be confused for deploy of attachment.
        # "deployment" should be set True for attaching an attachment
        # and set to False for detaching an attachment
        attach.update({"deployment": True})
        attach.update({"isAttached": True})
        attach.update({"extensionValues": ""})
        # NDFC expects lowercase-string booleans inside the instanceValues JSON payload.
        # NDFC-managed keys already present in have (isVPC, isActive, ...) are merged
        # back in later by diff_for_attach_deploy.
        # svi_enabled is an Ansible-side input; strip it before the version branch
        # so the raw key can never survive to the outgoing NDFC payload.
        svi_raw = attach.pop("svi_enabled", None)

        if self.dcnm_version >= 12.4:
            if svi_raw is None:
                svi_val = "true"
                attach["_svi_supplied"] = False
            else:
                svi_val = "true" if bool(svi_raw) else "false"
                attach["_svi_supplied"] = True
            attach.update({"instanceValues": json.dumps({"sviEnabled": svi_val})})
        else:
            if svi_raw is not None:
                self.module.fail_json(
                    msg=(
                        "svi_enabled is only supported on NDFC 12.4+. "
                        "Detected NDFC version: {0}. Remove svi_enabled from the "
                        "playbook or upgrade the controller.".format(self.dcnm_version)
                    )
                )
            attach.update({"instanceValues": ""})
        attach.update({"freeformConfig": attach.get("freeform_config")})
        attach.update({"is_deploy": deploy})

        if attach.get("tor_ports"):
            if role.lower() != "leaf":
                msg = "tor_ports for Networks cannot be attached to switch {0} with role {1}".format(attach["ip_address"], role)
                self.module.fail_json(msg=msg)
            for tor in attach.get("tor_ports"):
                torports = {}
                torports.update({"switch": self.inventory_data[tor["ip_address"]].get("logicalName")})
                torports.update({"torPorts": ",".join(tor["ports"])})
                torlist.append(torports)
            del attach["tor_ports"]
        attach.update({"torports": torlist})

        # Clean up vlan_id from attach dict before sending to API
        if "vlan_id" in attach:
            del attach["vlan_id"]

        if "freeform_config" in attach:
            del attach["freeform_config"]

        if "deploy" in attach:
            del attach["deploy"]
        del attach["ports"]
        del attach["ip_address"]

        return attach

    def get_deploy_switch_serials(self, network_names, is_undeploy=False):
        """
        Return list of switch serials affected by network deployments or undeployments.

        Uses centralized network_sn_attach_map for deploy operations and
        network_sn_detach_map for undeploy operations. The is_undeploy parameter
        explicitly controls which map to use.

        Args:
            network_names: Can be dict with "networkNames" key, string (comma-separated),
                         or list of network names
            is_undeploy: If True, reads from network_sn_detach_map (undeploy operations).
                        If False (default), reads from network_sn_attach_map (deploy operations).

        Returns:
            list: Ordered list of unique serial numbers
        """
        caller = inspect.stack()[1][3]

        msg = "ENTERED. "
        msg += f"caller: {caller}. "
        msg += f"network_names type: {type(network_names)}, is_undeploy: {is_undeploy}"
        self.log.debug(msg)

        # Parse network_names to list format
        if isinstance(network_names, dict):
            network_names = network_names.get("networkNames", "").split(",")
        elif isinstance(network_names, str):
            network_names = network_names.split(",")

        # Select the appropriate map based on operation type
        serial_map = self.network_sn_detach_map if is_undeploy else self.network_sn_attach_map

        map_type = "detach" if is_undeploy else "attach"
        msg = f"Using network_sn_{map_type}_map for serial lookup."
        self.log.debug(msg)

        # Collect serials maintaining order while avoiding duplicates
        serials = []
        seen = set()
        for network_name in network_names:
            network_name = network_name.strip()
            if not network_name:
                continue

            for serial in serial_map.get(network_name, set()):
                if serial not in seen:
                    seen.add(serial)
                    serials.append(serial)

        msg = f"Returning {len(serials)} serials for networks: {network_names}"
        self.log.debug(msg)

        msg = f"Serials: {serials}"
        self.log.debug(msg)
        return serials

    def get_delete_deploy_switch_serials(self, network_names):
        """
        Return switch serials affected by deleted networks using diff_detach data.

        This keeps compatibility with delete-specific callers while the main
        deploy path uses get_deploy_switch_serials(..., is_undeploy=True).
        """
        if isinstance(network_names, dict):
            network_names = network_names.get("networkNames", "").split(",")
        elif isinstance(network_names, str):
            network_names = network_names.split(",")

        requested_networks = [network_name.strip() for network_name in network_names if network_name.strip()]
        serials = []
        seen = set()

        for network in getattr(self, "diff_detach", []):
            if network.get("networkName") not in requested_networks:
                continue
            for attach in network.get("lanAttachList", []):
                serial = attach.get("serialNumber") or attach.get("switchSerialNo")
                if serial and serial not in seen:
                    seen.add(serial)
                    serials.append(serial)

        if serials:
            return serials

        if hasattr(self, "network_sn_detach_map"):
            return self.get_deploy_switch_serials(network_names, is_undeploy=True)

        return []

    def network_serial_payload_transform(self, payload: dict, is_undeploy: bool = False) -> dict:
        """
        Transform network deploy payload for multicluster/resource mode.

        Converts from:
            {"networkNames": "net1,net2,net3"}
        To:
            {"serial1": "net1,net2", "serial2": "net3"}

        Uses centralized network_sn_attach_map or network_sn_detach_map based on operation type.

        Args:
            payload: Deployment payload with networkNames key
            is_undeploy: If True, uses network_sn_detach_map (undeploy). If False (default), uses network_sn_attach_map (deploy).

        Returns:
            Transformed payload mapping serial numbers to comma-separated network names
        """
        caller = inspect.stack()[1][3]

        msg = "ENTERED. "
        msg += f"caller: {caller}. "
        msg += f"is_undeploy: {is_undeploy}"
        self.log.debug(msg)

        if not payload or "networkNames" not in payload:
            return payload

        network_names_str = payload["networkNames"]
        if not network_names_str:
            return {}

        # Parse the comma-separated network names
        network_names_list = [n.strip() for n in network_names_str.split(",")]

        # Select the appropriate map based on operation type
        network_to_serial_map = self.network_sn_detach_map if is_undeploy else self.network_sn_attach_map

        map_type = "detach" if is_undeploy else "attach"
        msg = f"Using network_sn_{map_type}_map for payload transformation."
        self.log.debug(msg)

        # Build serial -> networks mapping from centralized map
        serial_to_networks = {}
        for network_name in network_names_list:
            for serial in network_to_serial_map.get(network_name, set()):
                if serial not in serial_to_networks:
                    serial_to_networks[serial] = []
                serial_to_networks[serial].append(network_name)

        # Convert to multicluster format: {serialNumber: "net1,net2,net3"}
        result = {serial: ",".join(nets) for serial, nets in serial_to_networks.items()}

        msg = "Returning transformed payload: "
        msg += f"{json.dumps(result, indent=4)}"
        self.log.debug(msg)

        return result

    def network_serial_payload_transform_for_deploy(self, payload: dict) -> dict:
        """
        Transform final deploy payload using both attach and detach serial maps.

        The replaced/overridden paths can put both attach and detach work under
        diff_deploy.  Resource deploy must target every switch touched by either
        side of that diff.
        """
        caller = inspect.stack()[1][3]

        msg = "ENTERED. "
        msg += f"caller: {caller}."
        self.log.debug(msg)

        if not payload or "networkNames" not in payload:
            return payload

        network_names_str = payload["networkNames"]
        if not network_names_str:
            return {}

        network_names_list = []
        seen_networks = set()
        for network_name in network_names_str.split(","):
            network_name = network_name.strip()
            if network_name and network_name not in seen_networks:
                seen_networks.add(network_name)
                network_names_list.append(network_name)

        serial_to_networks = {}
        for network_name in network_names_list:
            serials = set()
            serials.update(self.network_sn_attach_map.get(network_name, set()))
            serials.update(self.network_sn_detach_map.get(network_name, set()))

            for serial in sorted(serials):
                if serial not in serial_to_networks:
                    serial_to_networks[serial] = []
                if network_name not in serial_to_networks[serial]:
                    serial_to_networks[serial].append(network_name)

        result = {serial: ",".join(networks) for serial, networks in serial_to_networks.items()}

        msg = "Returning combined transformed payload: "
        msg += f"{json.dumps(result, indent=4)}"
        self.log.debug(msg)

        return result

    def deploy_network_switches(self, network_names=None, is_rollback=False, is_undeploy=False):
        """
        Trigger switch-level config deploy for switches affected by network operations.

        Uses network attachment data to determine affected switches.
        Works for both deploy and undeploy operations.
        Handles response internally and updates self.result.

        Args:
            network_names: Networks to deploy/undeploy
            is_rollback: Whether this is a rollback operation
            is_undeploy: If True, uses detach map for undeploy. If False, uses attach map for deploy.
        """

        serials = self.get_deploy_switch_serials(network_names, is_undeploy=is_undeploy)
        if not serials:
            msg = "No switch serials found for config deploy."
            self.log.debug(msg)
            return

        method = "POST"
        deploy_path = self.paths["GET_NET_SWITCH_CONFIG_DEPLOY"].format(
            self.fabric,
            ",".join(serials)
        )

        resp = dcnm_send(self.module, method, deploy_path)

        if resp is not None:
            self.result["response"].append(resp)
            fail, self.result["changed"] = self.handle_response(resp, "deploy")
            if fail:
                if is_rollback:
                    self.failed_to_rollback = True
                    return
                self.failure(resp)

    def diff_for_create(self, want, have):
        caller = inspect.stack()[1][3]

        msg = "ENTERED. "
        msg += f"caller: {caller}. "
        self.log.debug(msg)

        # Possible update scenarios
        # vlanId - Changing vlanId on an already deployed network only affects new attachments
        # gwIpAddress - Changing the gwIpAddress needs all attachments to be re-deployed

        warn_msg = None
        if not have:
            return {}

        # Get skipped attributes for parent fabrics
        skipped_attributes = self.get_skipped_attributes()
        template_mapping = self.get_template_config_mapping()

        # Convert skipped spec attributes to template config keys
        skipped_template_keys = set()
        for attr in skipped_attributes:
            if attr in template_mapping:
                skipped_template_keys.add(template_mapping[attr])

        gw_changed = False
        tg_changed = False
        create = {}
        l2only_changed = False
        vn_changed = False
        intdesc_changed = False
        mtu_changed = False
        arpsup_changed = False
        dhcp_servers_changed = False
        dhcp_loopback_changed = False
        multicast_group_address_changed = False
        gwv6_changed = False
        sec_gw1_changed = False
        sec_gw2_changed = False
        sec_gw3_changed = False
        sec_gw4_changed = False
        trm_en_changed = False
        rt_both_changed = False
        l3gw_onbd_changed = False
        net_name_changed = False
        nf_en_changed = False
        intvlan_nfmon_changed = False
        vlan_nfmon_changed = False
        xconnect_changed = False
        ipv4_acl_in_changed = False

        if want.get("networkId") and want["networkId"] != have["networkId"]:
            self.module.fail_json(msg="networkId can not be updated on existing network: {0}".format(want["networkName"]))

        if have["vrf"] != want["vrf"]:
            self.module.fail_json(
                msg="The network {0} existing already can not change"
                " the VRF association from vrf:{1} to vrf:{2}".format(want["networkName"], have["vrf"], want["vrf"])
            )

        # displayName (the name shown in the ND GUI) is managed only when display_name
        # is set in the playbook. Otherwise the current one is kept, so that an update
        # does not undo a rename done in the ND GUI. A displayName change alone does
        # not need a redeploy, so it sets no *_changed flag.
        display_name_diff = False
        have_display_name = getattr(self, "have_display_names", {}).get(have["networkName"])
        if have_display_name:
            if want["networkName"] in getattr(self, "explicit_display_names", set()) and want.get("displayName"):
                display_name_diff = want["displayName"] != have_display_name
            else:
                want["displayName"] = have_display_name

        json_to_dict_want = json.loads(want["networkTemplateConfig"])
        json_to_dict_have = json.loads(have["networkTemplateConfig"])

        # A controller may return the patched field even when this invocation
        # did not opt in to managing it. Preserve that value in unrelated
        # standalone/parent updates instead of accidentally clearing it.
        if (
            not self._supports_ipv4_acl_in()
            and self.fabric_type not in ["multisite_child", "multicluster_child"]
            and self._has_ipv4_acl_in(json_to_dict_have)
        ):
            json_to_dict_want[self.IPV4_ACL_IN_TEMPLATE_KEY] = self._get_ipv4_acl_in(
                json_to_dict_have
            )
            json_to_dict_want.pop(self.IPV4_ACL_IN_LEGACY_TEMPLATE_KEY, None)
            want["networkTemplateConfig"] = json.dumps(json_to_dict_want)

        gw_ip_want = json_to_dict_want.get("gatewayIpAddress", "")
        gw_ip_have = json_to_dict_have.get("gatewayIpAddress", "")
        vlanId_want = json_to_dict_want.get("vlanId", "")
        vlanId_have = json_to_dict_have.get("vlanId")
        l2only_want = str(json_to_dict_want.get("isLayer2Only", "")).lower()
        l2only_have = str(json_to_dict_have.get("isLayer2Only", "")).lower()
        vlanName_want = json_to_dict_want.get("vlanName", "")
        vlanName_have = json_to_dict_have.get("vlanName", "")
        intDesc_want = json_to_dict_want.get("intfDescription", "")
        intDesc_have = json_to_dict_have.get("intfDescription", "")
        mtu_want = json_to_dict_want.get("mtu", "")
        mtu_have = json_to_dict_have.get("mtu", "")
        arpsup_want = str(json_to_dict_want.get("suppressArp", "")).lower()
        arpsup_have = str(json_to_dict_have.get("suppressArp", "")).lower()
        dhcp_servers_want = json_to_dict_want.get("dhcpServers", "")
        dhcp_servers_have = json_to_dict_have.get("dhcpServers", "")
        dhcp_loopback_want = str(json_to_dict_want.get("loopbackId", ""))
        dhcp_loopback_have = str(json_to_dict_have.get("loopbackId", ""))
        multicast_group_address_want = json_to_dict_want.get("mcastGroup", "")
        multicast_group_address_have = json_to_dict_have.get("mcastGroup", "")
        gw_ipv6_want = json_to_dict_want.get("gatewayIpV6Address", "")
        gw_ipv6_have = json_to_dict_have.get("gatewayIpV6Address", "")
        secip_gw1_want = json_to_dict_want.get("secondaryGW1", "")
        secip_gw1_have = json_to_dict_have.get("secondaryGW1", "")
        secip_gw2_want = json_to_dict_want.get("secondaryGW2", "")
        secip_gw2_have = json_to_dict_have.get("secondaryGW2", "")
        secip_gw3_want = json_to_dict_want.get("secondaryGW3", "")
        secip_gw3_have = json_to_dict_have.get("secondaryGW3", "")
        secip_gw4_want = json_to_dict_want.get("secondaryGW4", "")
        secip_gw4_have = json_to_dict_have.get("secondaryGW4", "")
        trmen_want = str(json_to_dict_want.get("trmEnabled", "")).lower()
        trmen_have = str(json_to_dict_have.get("trmEnabled", "")).lower()
        rt_both_want = str(json_to_dict_want.get("rtBothAuto", "")).lower()
        rt_both_have = str(json_to_dict_have.get("rtBothAuto", "")).lower()
        l3gw_onbd_want = str(json_to_dict_want.get("enableL3OnBorder", "")).lower()
        l3gw_onbd_have = str(json_to_dict_have.get("enableL3OnBorder", "")).lower()
        net_name_want = json_to_dict_want.get("networkName", "")
        net_name_have = json_to_dict_have.get("networkName", "")
        nf_en_want = str(json_to_dict_want.get("ENABLE_NETFLOW", "")).lower()
        nf_en_have = str(json_to_dict_have.get("ENABLE_NETFLOW", "")).lower()
        intvlan_nfen_want = json_to_dict_want.get("SVI_NETFLOW_MONITOR", "")
        intvlan_nfen_have = json_to_dict_have.get("SVI_NETFLOW_MONITOR", "")
        vlan_nfen_want = json_to_dict_want.get("VLAN_NETFLOW_MONITOR", "")
        vlan_nfen_have = json_to_dict_have.get("VLAN_NETFLOW_MONITOR", "")
        xconnect_want = str(json_to_dict_want.get("xconnect", "")).lower()
        xconnect_have = str(json_to_dict_have.get("xconnect", "")).lower()
        ipv4_acl_in_want = self._get_ipv4_acl_in(json_to_dict_want)
        ipv4_acl_in_have = self._get_ipv4_acl_in(json_to_dict_have)

        if vlanId_have != "":
            vlanId_have = int(vlanId_have)
        if vlanId_want != "":
            vlanId_want = int(vlanId_want)
        tag_want = json_to_dict_want.get("tag", "")
        tag_have = json_to_dict_have.get("tag")
        if tag_have != "":
            tag_have = int(tag_have)
        if mtu_have != "":
            mtu_have = int(mtu_have)

        if vlanId_want:

            # Build comparison conditions, skipping those in skipped_template_keys
            comparisons = []

            # Always compare network templates
            template_diff = have["networkTemplate"] != want["networkTemplate"]
            comparisons.append(template_diff)

            ext_template_diff = have["networkExtensionTemplate"] != want["networkExtensionTemplate"]
            comparisons.append(ext_template_diff)

            # Compare other attributes only if not skipped
            if "gatewayIpAddress" not in skipped_template_keys:
                gw_diff = gw_ip_have != gw_ip_want
                comparisons.append(gw_diff)

            if "vlanId" not in skipped_template_keys:
                vlan_diff = vlanId_have != vlanId_want
                comparisons.append(vlan_diff)

            if "tag" not in skipped_template_keys:
                tag_diff = tag_have != tag_want
                comparisons.append(tag_diff)

            if "isLayer2Only" not in skipped_template_keys:
                l2_diff = l2only_have != l2only_want
                comparisons.append(l2_diff)

            if "vlanName" not in skipped_template_keys:
                vname_diff = vlanName_have != vlanName_want
                comparisons.append(vname_diff)

            if "intfDescription" not in skipped_template_keys:
                intdesc_diff = intDesc_have != intDesc_want
                comparisons.append(intdesc_diff)

            if "mtu" not in skipped_template_keys:
                mtu_diff = mtu_have != mtu_want
                comparisons.append(mtu_diff)

            if "suppressArp" not in skipped_template_keys:
                arp_diff = arpsup_have != arpsup_want
                comparisons.append(arp_diff)

            if "dhcpServers" not in skipped_template_keys:
                dhcp_servers_diff = dhcp_servers_have != dhcp_servers_want
                comparisons.append(dhcp_servers_diff)

            if "loopbackId" not in skipped_template_keys:
                loopback_diff = dhcp_loopback_have != dhcp_loopback_want
                comparisons.append(loopback_diff)

            if "mcastGroup" not in skipped_template_keys:
                mcast_diff = multicast_group_address_have != multicast_group_address_want
                comparisons.append(mcast_diff)

            if "gatewayIpV6Address" not in skipped_template_keys:
                gwv6_diff = gw_ipv6_have != gw_ipv6_want
                comparisons.append(gwv6_diff)

            if "secondaryGW1" not in skipped_template_keys:
                secgw1_diff = secip_gw1_have != secip_gw1_want
                comparisons.append(secgw1_diff)

            if "secondaryGW2" not in skipped_template_keys:
                secgw2_diff = secip_gw2_have != secip_gw2_want
                comparisons.append(secgw2_diff)

            if "secondaryGW3" not in skipped_template_keys:
                secgw3_diff = secip_gw3_have != secip_gw3_want
                comparisons.append(secgw3_diff)

            if "secondaryGW4" not in skipped_template_keys:
                secgw4_diff = secip_gw4_have != secip_gw4_want
                comparisons.append(secgw4_diff)

            if "trmEnabled" not in skipped_template_keys:
                trm_diff = trmen_have != trmen_want
                comparisons.append(trm_diff)

            if "rtBothAuto" not in skipped_template_keys:
                rt_diff = rt_both_have != rt_both_want
                comparisons.append(rt_diff)

            if "enableL3OnBorder" not in skipped_template_keys:
                l3border_diff = l3gw_onbd_have != l3gw_onbd_want
                comparisons.append(l3border_diff)

            if "ENABLE_NETFLOW" not in skipped_template_keys:
                nf_diff = nf_en_have != nf_en_want
                comparisons.append(nf_diff)

            if "SVI_NETFLOW_MONITOR" not in skipped_template_keys:
                svi_nf_diff = intvlan_nfen_have != intvlan_nfen_want
                comparisons.append(svi_nf_diff)

            if "VLAN_NETFLOW_MONITOR" not in skipped_template_keys:
                vlan_nf_diff = vlan_nfen_have != vlan_nfen_want
                comparisons.append(vlan_nf_diff)

            if "networkName" not in skipped_template_keys:
                net_name_diff = net_name_have != net_name_want
                comparisons.append(net_name_diff)

            if "xconnect" not in skipped_template_keys:
                xconnect_diff = xconnect_have != xconnect_want
                comparisons.append(xconnect_diff)

            if (
                self._supports_ipv4_acl_in()
                and self.IPV4_ACL_IN_TEMPLATE_KEY not in skipped_template_keys
            ):
                ipv4_acl_in_diff = ipv4_acl_in_have != ipv4_acl_in_want
                comparisons.append(ipv4_acl_in_diff)

            comparisons.append(display_name_diff)

            if any(comparisons):
                # The network updates with missing networkId will have to use existing
                # networkId from the instance of the same network on DCNM.

                if vlanId_have != vlanId_want:
                    warn_msg = "The VLAN change will effect only new attachments."

                if gw_ip_have != gw_ip_want:
                    gw_changed = True
                if tag_have != tag_want:
                    tg_changed = True
                if l2only_have != l2only_want:
                    l2only_changed = True
                if vlanName_have != vlanName_want:
                    vn_changed = True
                if intDesc_have != intDesc_want:
                    intdesc_changed = True
                if mtu_have != mtu_want:
                    mtu_changed = True
                if arpsup_have != arpsup_want:
                    arpsup_changed = True
                if dhcp_servers_have != dhcp_servers_want:
                    dhcp_servers_changed = True
                if dhcp_loopback_have != dhcp_loopback_want:
                    dhcp_loopback_changed = True
                if multicast_group_address_have != multicast_group_address_want:
                    multicast_group_address_changed = True
                if gw_ipv6_have != gw_ipv6_want:
                    gwv6_changed = True
                if secip_gw1_have != secip_gw1_want:
                    sec_gw1_changed = True
                if secip_gw2_have != secip_gw2_want:
                    sec_gw2_changed = True
                if secip_gw3_have != secip_gw3_want:
                    sec_gw3_changed = True
                if secip_gw4_have != secip_gw4_want:
                    sec_gw4_changed = True
                if trmen_have != trmen_want:
                    trm_en_changed = True
                if rt_both_have != rt_both_want:
                    rt_both_changed = True
                if l3gw_onbd_have != l3gw_onbd_want:
                    l3gw_onbd_changed = True
                if net_name_have != net_name_want:
                    net_name_changed = True
                if self.dcnm_version > 11:
                    if nf_en_have != nf_en_want:
                        nf_en_changed = True
                    if intvlan_nfen_have != intvlan_nfen_want:
                        intvlan_nfmon_changed = True
                    if vlan_nfen_have != vlan_nfen_want:
                        vlan_nfmon_changed = True
                if self._ndfc_version_gte("12.4.1"):
                    if xconnect_have != xconnect_want:
                        xconnect_changed = True
                if self._supports_ipv4_acl_in():
                    if ipv4_acl_in_have != ipv4_acl_in_want:
                        ipv4_acl_in_changed = True

                want.update({"networkId": have["networkId"]})
                create = want

        else:

            # Build comparison conditions, skipping those in skipped_template_keys
            comparisons = []

            # Always compare network templates
            template_diff = have["networkTemplate"] != want["networkTemplate"]
            comparisons.append(template_diff)

            ext_template_diff = have["networkExtensionTemplate"] != want["networkExtensionTemplate"]
            comparisons.append(ext_template_diff)

            # Compare other attributes only if not skipped
            if "gatewayIpAddress" not in skipped_template_keys:
                gw_diff = gw_ip_have != gw_ip_want
                comparisons.append(gw_diff)

            if "vlanId" not in skipped_template_keys:
                vlan_diff = vlanId_have != vlanId_want
                comparisons.append(vlan_diff)

            if "tag" not in skipped_template_keys:
                tag_diff = tag_have != tag_want
                comparisons.append(tag_diff)

            if "isLayer2Only" not in skipped_template_keys:
                l2_diff = l2only_have != l2only_want
                comparisons.append(l2_diff)

            if "vlanName" not in skipped_template_keys:
                vname_diff = vlanName_have != vlanName_want
                comparisons.append(vname_diff)

            if "intfDescription" not in skipped_template_keys:
                intdesc_diff = intDesc_have != intDesc_want
                comparisons.append(intdesc_diff)

            if "mtu" not in skipped_template_keys:
                mtu_diff = mtu_have != mtu_want
                comparisons.append(mtu_diff)

            if "suppressArp" not in skipped_template_keys:
                arp_diff = arpsup_have != arpsup_want
                comparisons.append(arp_diff)

            if "dhcpServers" not in skipped_template_keys:
                dhcp_servers_diff = dhcp_servers_have != dhcp_servers_want
                comparisons.append(dhcp_servers_diff)

            if "loopbackId" not in skipped_template_keys:
                loopback_diff = dhcp_loopback_have != dhcp_loopback_want
                comparisons.append(loopback_diff)

            if "mcastGroup" not in skipped_template_keys:
                mcast_diff = multicast_group_address_have != multicast_group_address_want
                comparisons.append(mcast_diff)

            if "gatewayIpV6Address" not in skipped_template_keys:
                gwv6_diff = gw_ipv6_have != gw_ipv6_want
                comparisons.append(gwv6_diff)

            if "secondaryGW1" not in skipped_template_keys:
                secgw1_diff = secip_gw1_have != secip_gw1_want
                comparisons.append(secgw1_diff)

            if "secondaryGW2" not in skipped_template_keys:
                secgw2_diff = secip_gw2_have != secip_gw2_want
                comparisons.append(secgw2_diff)

            if "secondaryGW3" not in skipped_template_keys:
                secgw3_diff = secip_gw3_have != secip_gw3_want
                comparisons.append(secgw3_diff)

            if "secondaryGW4" not in skipped_template_keys:
                secgw4_diff = secip_gw4_have != secip_gw4_want
                comparisons.append(secgw4_diff)

            if "trmEnabled" not in skipped_template_keys:
                trm_diff = trmen_have != trmen_want
                comparisons.append(trm_diff)

            if "rtBothAuto" not in skipped_template_keys:
                rt_diff = rt_both_have != rt_both_want
                comparisons.append(rt_diff)

            if "enableL3OnBorder" not in skipped_template_keys:
                l3border_diff = l3gw_onbd_have != l3gw_onbd_want
                comparisons.append(l3border_diff)

            if "ENABLE_NETFLOW" not in skipped_template_keys:
                nf_diff = nf_en_have != nf_en_want
                comparisons.append(nf_diff)

            if "SVI_NETFLOW_MONITOR" not in skipped_template_keys:
                svi_nf_diff = intvlan_nfen_have != intvlan_nfen_want
                comparisons.append(svi_nf_diff)

            if "VLAN_NETFLOW_MONITOR" not in skipped_template_keys:
                vlan_nf_diff = vlan_nfen_have != vlan_nfen_want
                comparisons.append(vlan_nf_diff)

            if "networkName" not in skipped_template_keys:
                net_name_diff = net_name_have != net_name_want
                comparisons.append(net_name_diff)

            if "xconnect" not in skipped_template_keys:
                xconnect_diff = xconnect_have != xconnect_want
                comparisons.append(xconnect_diff)

            if (
                self._supports_ipv4_acl_in()
                and self.IPV4_ACL_IN_TEMPLATE_KEY not in skipped_template_keys
            ):
                ipv4_acl_in_diff = ipv4_acl_in_have != ipv4_acl_in_want
                comparisons.append(ipv4_acl_in_diff)

            comparisons.append(display_name_diff)

            if any(comparisons):
                # The network updates with missing networkId will have to use existing
                # networkId from the instance of the same network on DCNM.

                if gw_ip_have != gw_ip_want:
                    gw_changed = True
                if tag_have != tag_want:
                    tg_changed = True
                if l2only_have != l2only_want:
                    l2only_changed = True
                if vlanName_have != vlanName_want:
                    vn_changed = True
                if intDesc_have != intDesc_want:
                    intdesc_changed = True
                if mtu_have != mtu_want:
                    mtu_changed = True
                if arpsup_have != arpsup_want:
                    arpsup_changed = True
                if dhcp_servers_have != dhcp_servers_want:
                    dhcp_servers_changed = True
                if dhcp_loopback_have != dhcp_loopback_want:
                    dhcp_loopback_changed = True
                if multicast_group_address_have != multicast_group_address_want:
                    multicast_group_address_changed = True
                if gw_ipv6_have != gw_ipv6_want:
                    gwv6_changed = True
                if secip_gw1_have != secip_gw1_want:
                    sec_gw1_changed = True
                if secip_gw2_have != secip_gw2_want:
                    sec_gw2_changed = True
                if secip_gw3_have != secip_gw3_want:
                    sec_gw3_changed = True
                if secip_gw4_have != secip_gw4_want:
                    sec_gw4_changed = True
                if trmen_have != trmen_want:
                    trm_en_changed = True
                if rt_both_have != rt_both_want:
                    rt_both_changed = True
                if l3gw_onbd_have != l3gw_onbd_want:
                    l3gw_onbd_changed = True
                if net_name_have != net_name_want:
                    net_name_changed = True
                if self.dcnm_version > 11:
                    if nf_en_have != nf_en_want:
                        nf_en_changed = True
                    if intvlan_nfen_have != intvlan_nfen_want:
                        intvlan_nfmon_changed = True
                    if vlan_nfen_have != vlan_nfen_want:
                        vlan_nfmon_changed = True
                if self._ndfc_version_gte("12.4.1"):
                    if xconnect_have != xconnect_want:
                        xconnect_changed = True
                if self._supports_ipv4_acl_in():
                    if ipv4_acl_in_have != ipv4_acl_in_want:
                        ipv4_acl_in_changed = True

                want.update({"networkId": have["networkId"]})
                create = want

        return (
            create,
            gw_changed,
            tg_changed,
            warn_msg,
            l2only_changed,
            vn_changed,
            intdesc_changed,
            mtu_changed,
            arpsup_changed,
            dhcp_servers_changed,
            dhcp_loopback_changed,
            multicast_group_address_changed,
            gwv6_changed,
            sec_gw1_changed,
            sec_gw2_changed,
            sec_gw3_changed,
            sec_gw4_changed,
            trm_en_changed,
            rt_both_changed,
            l3gw_onbd_changed,
            net_name_changed,
            nf_en_changed,
            intvlan_nfmon_changed,
            vlan_nfmon_changed,
            xconnect_changed,
            ipv4_acl_in_changed,
        )

    def update_create_params(self, net):
        caller = inspect.stack()[1][3]

        msg = "ENTERED. "
        msg += f"caller: {caller}. "
        self.log.debug(msg)

        if not net:
            return net

        state = self.params["state"]

        n_template = net.get("net_template", "Default_Network_Universal")
        ne_template = net.get("net_extension_template", "Default_Network_Extension_Universal")

        if state == "deleted":
            net_upd = {
                "fabric": self.fabric,
                "networkName": net["net_name"],
                "networkId": net.get("net_id", None),  # Network id will be auto generated in get_diff_merge()
                "networkTemplate": n_template,
                "networkExtensionTemplate": ne_template,
            }
        else:
            net_upd = {
                "fabric": self.fabric,
                "vrf": net.get("vrf_name"),
                "networkName": net["net_name"],
                "displayName": net.get("display_name") or net["net_name"],
                "networkId": net.get("net_id", None),  # Network id will be auto generated in get_diff_merge()
                "networkTemplate": n_template,
                "networkExtensionTemplate": ne_template,
            }

        template_conf = {
            "vlanId": net.get("vlan_id"),
            "gatewayIpAddress": net.get("gw_ip_subnet", ""),
            "isLayer2Only": net.get("is_l2only", False),
            "tag": net.get("routing_tag"),
            "vlanName": net.get("vlan_name", ""),
            "intfDescription": net.get("int_desc", ""),
            "mtu": net.get("mtu_l3intf", ""),
            "suppressArp": net.get("arp_suppress", False),
            "dhcpServerAddr1": net.get("dhcp_srvr1_ip", ""),
            "dhcpServerAddr2": net.get("dhcp_srvr2_ip", ""),
            "dhcpServerAddr3": net.get("dhcp_srvr3_ip", ""),
            "vrfDhcp": net.get("dhcp_srvr1_vrf", ""),
            "vrfDhcp2": net.get("dhcp_srvr2_vrf", ""),
            "vrfDhcp3": net.get("dhcp_srvr3_vrf", ""),
            "dhcpServers": [
                {"srvrAddr": srvr["srvr_ip"], "srvrVrf": srvr.get("srvr_vrf", "")} for srvr in net.get("dhcp_servers", [])
            ],
        }

        dhcp_loopback_val = net.get("dhcp_loopback_id", "")

        template_conf.update({
            "loopbackId": dhcp_loopback_val,
            "mcastGroup": net.get("multicast_group_address", ""),
            "gatewayIpV6Address": net.get("gw_ipv6_subnet", ""),
            "secondaryGW1": net.get("secondary_ip_gw1", ""),
            "secondaryGW2": net.get("secondary_ip_gw2", ""),
            "secondaryGW3": net.get("secondary_ip_gw3", ""),
            "secondaryGW4": net.get("secondary_ip_gw4", ""),
            "trmEnabled": net.get("trm_enable", False),
            "rtBothAuto": net.get("route_target_both", False),
            "enableL3OnBorder": net.get("l3gw_on_border", False),
            "networkName": net.get("net_name", False),
        })

        if self.dcnm_version > 11:
            template_conf.update(ENABLE_NETFLOW=net.get("netflow_enable", False))
            template_conf.update(SVI_NETFLOW_MONITOR=net.get("intfvlan_nf_monitor", ""))
            template_conf.update(VLAN_NETFLOW_MONITOR=net.get("vlan_nf_monitor", ""))
        if self._ndfc_version_gte("12.4.1"):
            xconnect = net.get("xconnect")
            template_conf.update(
                xconnect=False if xconnect is None else xconnect
            )
        if self._supports_ipv4_acl_in():
            template_conf[self.IPV4_ACL_IN_TEMPLATE_KEY] = (
                net.get("ipv4_acl_in") or ""
            )

        if template_conf["vlanId"] is None:
            template_conf["vlanId"] = ""
        if template_conf["tag"] is None:
            template_conf["tag"] = ""
        if template_conf["vlanName"] is None:
            template_conf["vlanName"] = ""
        if template_conf["intfDescription"] is None:
            template_conf["intfDescription"] = ""
        if template_conf["mtu"] is None:
            template_conf["mtu"] = ""
        if template_conf["vrfDhcp"] is None:
            template_conf["vrfDhcp"] = ""
        if template_conf["vrfDhcp2"] is None:
            template_conf["vrfDhcp2"] = ""
        if template_conf["vrfDhcp3"] is None:
            template_conf["vrfDhcp3"] = ""
        if template_conf["dhcpServers"] == []:
            dhcp_srvr_list = []
            if template_conf["dhcpServerAddr1"] != "":
                dhcp_srvr_list.append({"srvrAddr": template_conf["dhcpServerAddr1"], "srvrVrf": template_conf["vrfDhcp"]})
            if template_conf["dhcpServerAddr2"] != "":
                dhcp_srvr_list.append({"srvrAddr": template_conf["dhcpServerAddr2"], "srvrVrf": template_conf["vrfDhcp2"]})
            if template_conf["dhcpServerAddr3"] != "":
                dhcp_srvr_list.append({"srvrAddr": template_conf["dhcpServerAddr3"], "srvrVrf": template_conf["vrfDhcp3"]})
            if dhcp_srvr_list != []:
                template_conf["dhcpServers"] = json.dumps(dict(dhcpServers=dhcp_srvr_list), separators=(",", ":"))
            else:
                template_conf["dhcpServers"] = ""
        elif template_conf["dhcpServers"] != []:
            dhcp_srvr_list = template_conf["dhcpServers"]
            template_conf["dhcpServers"] = json.dumps(dict(dhcpServers=dhcp_srvr_list), separators=(",", ":"))
        if template_conf["loopbackId"] is None:
            template_conf["loopbackId"] = ""
        if self.is_ms_fabric is True:
            template_conf.pop("mcastGroup")
        else:
            if template_conf["mcastGroup"] is None:
                template_conf["mcastGroup"] = ""
        if template_conf["gatewayIpV6Address"] is None:
            template_conf["gatewayIpV6Address"] = ""
        if template_conf["secondaryGW1"] is None:
            template_conf["secondaryGW1"] = ""
        if template_conf["secondaryGW2"] is None:
            template_conf["secondaryGW2"] = ""
        if template_conf["secondaryGW3"] is None:
            template_conf["secondaryGW3"] = ""
        if template_conf["secondaryGW4"] is None:
            template_conf["secondaryGW4"] = ""
        # Query/delete never write this template. Merged intent may be partial
        # until update_want() restores omitted slots, so only its gap check waits.
        if self.fabric_type not in ["multisite_child", "multicluster_child"] and state not in ("query", "deleted"):
            self.apply_secondary_gws_compat(template_conf, defer_prefix_fail_closed=(state == "merged"))
        if self.dcnm_version > 11:
            if template_conf["SVI_NETFLOW_MONITOR"] is None:
                template_conf["SVI_NETFLOW_MONITOR"] = ""
            if template_conf["VLAN_NETFLOW_MONITOR"] is None:
                template_conf["VLAN_NETFLOW_MONITOR"] = ""

        net_upd.update({"networkTemplateConfig": json.dumps(template_conf)})

        return net_upd

    def normalize_have_network(self, network):
        net = copy.deepcopy(network)

        # The reduced template below drops PVLAN template keys. Keep the
        # controller copy so a PVLAN update can resend the full template.
        if self.pvlan_type_of(network):
            self.__dict__.setdefault("pvlan_have_raw", {})[network.get("networkName")] = copy.deepcopy(network)

        json_to_dict = net.get("networkTemplateConfig", {})
        if isinstance(json_to_dict, str):
            json_to_dict = json.loads(json_to_dict)

        t_conf = {
            "vlanId": json_to_dict.get("vlanId", ""),
            "gatewayIpAddress": json_to_dict.get("gatewayIpAddress", ""),
            "isLayer2Only": json_to_dict.get("isLayer2Only", False),
            "tag": json_to_dict.get("tag", ""),
            "vlanName": json_to_dict.get("vlanName", ""),
            "intfDescription": json_to_dict.get("intfDescription", ""),
            "mtu": json_to_dict.get("mtu", ""),
            "suppressArp": json_to_dict.get("suppressArp", False),
            "dhcpServerAddr1": json_to_dict.get("dhcpServerAddr1", ""),
            "dhcpServerAddr2": json_to_dict.get("dhcpServerAddr2", ""),
            "dhcpServerAddr3": json_to_dict.get("dhcpServerAddr3", ""),
            "vrfDhcp": json_to_dict.get("vrfDhcp", ""),
            "vrfDhcp2": json_to_dict.get("vrfDhcp2", ""),
            "vrfDhcp3": json_to_dict.get("vrfDhcp3", ""),
            "dhcpServers": json_to_dict.get("dhcpServers", ""),
            "loopbackId": json_to_dict.get("loopbackId", ""),
            "mcastGroup": json_to_dict.get("mcastGroup", ""),
            "gatewayIpV6Address": json_to_dict.get("gatewayIpV6Address", ""),
            "secondaryGW1": json_to_dict.get("secondaryGW1", ""),
            "secondaryGW2": json_to_dict.get("secondaryGW2", ""),
            "secondaryGW3": json_to_dict.get("secondaryGW3", ""),
            "secondaryGW4": json_to_dict.get("secondaryGW4", ""),
            "trmEnabled": json_to_dict.get("trmEnabled", False),
            "rtBothAuto": json_to_dict.get("rtBothAuto", False),
            "enableL3OnBorder": json_to_dict.get("enableL3OnBorder", False),
            "networkName": json_to_dict.get("networkName", False),
        }

        if self.dcnm_version > 11:
            t_conf.update(ENABLE_NETFLOW=json_to_dict.get("ENABLE_NETFLOW", False))
            t_conf.update(SVI_NETFLOW_MONITOR=json_to_dict.get("SVI_NETFLOW_MONITOR", ""))
            t_conf.update(VLAN_NETFLOW_MONITOR=json_to_dict.get("VLAN_NETFLOW_MONITOR", ""))
        if "xconnect" in json_to_dict:
            t_conf.update(xconnect=json_to_dict["xconnect"])
        if self._has_ipv4_acl_in(json_to_dict):
            t_conf[self.IPV4_ACL_IN_TEMPLATE_KEY] = self._get_ipv4_acl_in(
                json_to_dict
            )

        if self.fabric_type not in ["multisite_child", "multicluster_child"]:
            secondary_gws_key_present = "secondaryGWs" in json_to_dict
            if secondary_gws_key_present:
                t_conf["secondaryGWs"] = json_to_dict.get("secondaryGWs")

            # Read-only and delete-only paths preserve controller state. In
            # overridden state, validate only networks retained for update.
            module = getattr(self, "module", None)
            state = getattr(module, "params", {}).get("state") if module is not None else None

            skip_aggregate_validation = state in ("query", "deleted")
            if state == "overridden":
                skip_aggregate_validation = net.get("networkName") not in self.want_create_names

            if not skip_aggregate_validation:
                self.apply_secondary_gws_compat(t_conf, validate_remote=secondary_gws_key_present)

        if "mcastGroup" not in json_to_dict:
            del t_conf["mcastGroup"]

        net.update({"networkTemplateConfig": json.dumps(t_conf)})
        # displayName is the name shown (and renamed) in the ND GUI. Keep it so
        # diff_for_create can preserve or compare it.
        self.__dict__.setdefault("have_display_names", {})[net.get("networkName")] = net.get("displayName")
        net.pop("displayName", None)
        net.pop("serviceNetworkTemplate", None)
        net.pop("source", None)

        return net

    @staticmethod
    def is_missing_named_network_response(resp):
        if not isinstance(resp, dict):
            return False

        return_code = resp.get("RETURN_CODE")
        data = resp.get("DATA")

        # Check for non-onemanage 400 error: "Invalid network name"
        if return_code == 400:
            if not isinstance(data, dict):
                return False

            message = data.get("message", "")
            if not isinstance(message, str):
                return False

            return message.lower() == "invalid network name"

        # Check for onemanage 500 error: "Network ... not found in cache"
        if return_code == 500:
            if not isinstance(data, str):
                return False

            # Check for the onemanage-specific "not found in cache" message
            return "not found in cache" in data.lower()

        return False

    def _overlay_have_freeform_from_switch_details(self, have_attach, network_to_sns):
        """
        NDFC's /networks/attachments GET does not include per-attach freeformConfig.
        The per-attach freeform CLI is stored as a switch policy with template
        switch_freeform_config. This method fetches all policies for each switch
        that has attachments in have_attach, filters for the freeform template,
        and overlays nvPairs.CONF onto the matching have_attach entries so
        diff_for_attach_deploy can detect freeform-only updates and explicit clears.

        Match NDFC's Config_Profile secondary entity first, then legacy network
        hints in entityName, description or nvPairs. A sole task candidate is
        not proof of ownership: the switch may have unrelated freeform policies.
        Raw policy dicts are logged at debug level so we can refine matching once
        we have concrete NDFC responses.
        """
        if not network_to_sns:
            return

        attach_by_key = {}
        for net_attach in have_attach:
            net_name = net_attach.get("networkName")
            for attach in net_attach.get("lanAttachList", []):
                sn = attach.get("serialNumber")
                if net_name and sn:
                    attach_by_key[(net_name, sn)] = attach

        serial_to_networks = {}
        for net, serials in network_to_sns.items():
            for sn in serials or []:
                serial_to_networks.setdefault(sn, []).append(net)

        for serial in sorted(serial_to_networks.keys()):
            path = self.paths["GET_SWITCH_POLICIES"].format(serial)
            try:
                resp = dcnm_send(self.module, "GET", path)
            except Exception as exc:
                self.log.debug(
                    "_overlay_have_freeform_from_switch_details: fetch failed for serial %s:%s", serial, exc
                )
                continue

            if not isinstance(resp, dict) or resp.get("RETURN_CODE") != 200:
                continue
            data = resp.get("DATA")
            if not isinstance(data, list):
                continue

            candidate_networks = serial_to_networks[serial]
            # NDFC generates a PVLAN_CONFIG switch_freeform policy (and a
            # switch_freeform_config child whose source is the parent policy ID)
            # for each PVLAN primary. It carries the primary as Config_Profile but
            # is controller-owned association config, not attachment freeform.
            pvlan_policy_ids = {
                policy.get("policyId")
                for policy in data
                if isinstance(policy, dict) and policy.get("source") == "PVLAN_CONFIG" and policy.get("policyId")
            }
            for policy in data:
                if not isinstance(policy, dict):
                    continue
                if policy.get("templateName") not in ("switch_freeform_config", "switch_freeform"):
                    continue
                if policy.get("source") == "PVLAN_CONFIG" or policy.get("source") in pvlan_policy_ids:
                    continue
                nv_pairs = policy.get("nvPairs") or {}
                conf = nv_pairs.get("CONF")
                if conf is None:
                    continue

                self.log.debug(
                    "_overlay_have_freeform_from_switch_details: candidate policy on %s: "
                    "entityName= %r description=%r nvPairs.keys=%r", serial,
                    policy.get('entityName'), policy.get('description'), list(nv_pairs.keys())
                )

                scope_network = self._match_freeform_policy_to_network(policy, candidate_networks)
                if scope_network is None:
                    continue

                target = attach_by_key.get((scope_network, serial))
                if target is None:
                    continue
                target["freeformConfig"] = conf

    @staticmethod
    def _match_freeform_policy_to_network(policy, candidate_networks):
        """Best-effort match a switch_freeform_config policy to one of the
        candidate networks attached to the same switch. Returns the matched
        network name or None. Even a single candidate requires a network hint;
        otherwise switch-wide policies could be mistaken for attachment CLI.
        """
        if not candidate_networks:
            return None

        nv_pairs = policy.get("nvPairs") or {}
        # Overlay freeform policies identify their network as a secondary
        # Config_Profile; their primary entity is just SWITCH. Generated CLI
        # policies expose top-level fields, while the parent Python policy also
        # carries SECENTTYPE/SECENTITY in nvPairs. Explicit ownership outside
        # this task must not fall through to a weaker description match.
        for entity_type, profile_name in (
            (policy.get("secondaryEntityType"), policy.get("secondaryEntityName")),
            (nv_pairs.get("SECENTTYPE"), nv_pairs.get("SECENTITY")),
        ):
            if str(entity_type).lower() == "config_profile" and profile_name:
                return profile_name if profile_name in candidate_networks else None

        entity_name = policy.get("entityName") or ""
        for net in candidate_networks:
            if entity_name == net:
                return net

        description = policy.get("description") or ""
        for net in candidate_networks:
            if net and net in description:
                return net

        for candidate_field in ("NETWORK_NAME", "networkName", "network_name"):
            value = nv_pairs.get(candidate_field)
            if not value:
                continue
            for net in candidate_networks:
                if value == net:
                    return net

        return None

    def add_renamed_network_hint(self, resp):
        """
        Explain a create request that ND rejected because the network already exists.

        Renaming a network in the ND GUI changes only its displayName: its
        networkName, which this module uses as net_name, stays the same. A playbook
        that uses the new name makes the module create the network again, and ND
        rejects the request with "A network with id ... already exists".

        When resp is such an error, read the networks of the fabric and look for a
        network whose displayName, or networkId, matches a network the module tried
        to create. The fabric is read only in this error case.

        Args:
            resp (dict or str): Failed ND response.

        Returns:
            dict or str: resp, with an explanation added if such a network is found.
        """
        if "already exists" not in str(resp).lower():
            return resp

        have_names = {net["networkName"] for net in self.have_create}
        creates = [net for net in self.want_create if net["networkName"] not in have_names]
        if not creates:
            return resp

        path = self.paths["GET_NET"].format(self.fabric)
        networks = dcnm_send(self.module, "GET", path)
        inventory = networks.get("DATA") if isinstance(networks, dict) else None
        if not isinstance(inventory, list):
            return resp

        for want in creates:
            net_name = want["networkName"]
            net_id = want.get("networkId")
            for net in inventory:
                if not isinstance(net, dict) or net.get("networkName") == net_name:
                    continue
                if net.get("displayName") == net_name:
                    reason = "has this name as its displayName (the name shown in the ND GUI)"
                elif net_id is not None and str(net.get("networkId")) == str(net_id):
                    reason = "already uses networkId {0}".format(net_id)
                else:
                    continue
                hint = (
                    "Network '{0}' does not exist in fabric '{1}', but network '{2}' "
                    "(displayName: '{3}', networkId: {4}) {5}. net_name must be the ND "
                    "networkName, which does not change when the network is renamed in "
                    "the ND GUI. To manage this network, set net_name to '{2}' and "
                    "display_name to '{0}'.".format(
                        net_name, self.fabric, net.get("networkName"), net.get("displayName"), net.get("networkId"), reason
                    )
                )
                if isinstance(resp, dict):
                    resp = copy.deepcopy(resp)
                    resp["RENAMED_NETWORK"] = hint
                else:
                    resp = "{0} {1}".format(resp, hint)
                return resp

        return resp

    def get_have(self):
        caller = inspect.stack()[1][3]

        msg = "ENTERED. "
        msg += f"caller: {caller}. "
        self.log.debug(msg)

        have_create = []
        have_deploy = {}

        curr_networks = []
        dep_networks = []

        l2only_configured = False

        state = self.params["state"]

        method = "GET"
        path = self.paths["GET_VRF"].format(self.fabric)

        vrf_objects = dcnm_send(self.module, method, path)

        missing_fabric, not_ok = self.handle_response(vrf_objects, "query_dcnm")

        if missing_fabric or not_ok:
            msg1 = "Fabric {0} not present on DCNM".format(self.fabric)
            msg2 = "Unable to find VRFs under fabric: {0}".format(self.fabric)

            self.module.fail_json(msg=msg1 if missing_fabric else msg2)
            return

        if not state == "deleted" and not state == "query":
            if self.config:
                for net in self.config:
                    vrf_found = False
                    vrf_missing = net.get("vrf_name", "NA")
                    if (vrf_missing == "NA" or vrf_missing == "") and net.get("is_l2only", False) is True:
                        # set vrf_missing to NA again as it can be ""
                        vrf_missing = "NA"
                        vrf_found = True
                        l2only_configured = True
                        continue
                    if vrf_objects["DATA"]:
                        for vrf in vrf_objects["DATA"]:
                            if vrf_missing == vrf["vrfName"]:
                                vrf_found = True
                                break
                    if not vrf_found:
                        self.module.fail_json(msg="VRF: {0} is missing in fabric: {1}".format(vrf_missing, self.fabric))

        requested_networks = []
        requested_network_set = set()

        if self.config:
            seen_networks = set()
            for net in self.config:
                net_name = net.get("net_name")
                if not net_name or net_name in seen_networks:
                    continue
                seen_networks.add(net_name)
                requested_networks.append(net_name)
            requested_network_set = set(requested_networks)

        use_large_config_bulk_inventory = (
            state in ["merged", "replaced", "deleted"]
            and bool(requested_networks)
            and len(requested_networks) >= self.BULK_GET_HAVE_NETWORK_THRESHOLD
        )
        use_targeted_network_lookups = (
            state in ["merged", "replaced", "deleted"] and bool(requested_networks) and not use_large_config_bulk_inventory
        )
        use_bulk_network_inventory = state == "overridden" or use_large_config_bulk_inventory
        filter_bulk_inventory_to_requested_networks = use_large_config_bulk_inventory

        if use_targeted_network_lookups:
            for network_name in requested_networks:
                path = self.paths["GET_NET_NAME"].format(self.fabric, network_name)
                network = dcnm_send(self.module, method, path)

                missing_network, not_ok = self.handle_response(network, "query_dcnm")

                if missing_network or self.is_missing_named_network_response(network):
                    continue
                if not_ok:
                    msg = "Unable to find network: {0} under fabric: {1}".format(network_name, self.fabric)
                    self.module.fail_json(msg=msg)

                network_data = network.get("DATA")
                if not network_data:
                    continue
                if isinstance(network_data, list):
                    if not network_data:
                        continue
                    network_data = network_data[0]

                normalized_net = self.normalize_have_network(network_data)
                curr_networks.append(normalized_net["networkName"])
                have_create.append(normalized_net)
        elif use_bulk_network_inventory:
            path = self.paths["GET_NET"].format(self.fabric)
            networks = dcnm_send(self.module, method, path)

            if networks.get("DATA"):
                for net in networks["DATA"]:
                    if filter_bulk_inventory_to_requested_networks and net.get("networkName") not in requested_network_set:
                        continue
                    normalized_net = self.normalize_have_network(net)
                    curr_networks.append(normalized_net["networkName"])
                    have_create.append(normalized_net)
        else:
            for vrf in vrf_objects["DATA"]:

                path = self.paths["GET_VRF_NET"].format(self.fabric, vrf["vrfName"])

                networks_per_vrf = dcnm_send(self.module, method, path)

                if not networks_per_vrf["DATA"]:
                    continue

                for net in networks_per_vrf["DATA"]:
                    normalized_net = self.normalize_have_network(net)
                    curr_networks.append(normalized_net["networkName"])
                    have_create.append(normalized_net)

        if (l2only_configured is True and not use_bulk_network_inventory) or (
            state == "deleted" and not use_targeted_network_lookups
        ):
            path = self.paths["GET_VRF_NET"].format(self.fabric, "NA")
            networks_per_navrf = dcnm_send(self.module, method, path)

            if networks_per_navrf.get("DATA"):
                for l2net in networks_per_navrf["DATA"]:
                    json_to_dict = json.loads(l2net["networkTemplateConfig"])
                    if json_to_dict.get("vrfName", l2net.get("vrf", "")) == "NA":
                        normalized_net = self.normalize_have_network(l2net)
                        curr_networks.append(normalized_net["networkName"])
                        have_create.append(normalized_net)

        if not curr_networks:
            return

        net_attach_objects = dcnm_get_url(
            self.module,
            self.fabric,
            self.paths["GET_NET_ATTACH"],
            ",".join(curr_networks),
            "networks",
        )

        if not net_attach_objects["DATA"]:
            return

        if self.fabric_type == "multicluster_parent":
            net_attach_objects["DATA"] = sanitize_lan_attach_list(
                net_attach_objects.get("DATA")
            )

        for net_attach in net_attach_objects["DATA"]:
            if not net_attach.get("lanAttachList"):
                continue
            attach_list = net_attach["lanAttachList"]
            dep_net = ""
            for attach in attach_list:
                torlist = []
                attach_state = bool(attach.get("isLanAttached", False))
                deploy = attach_state
                deployed = False
                if attach_state and (attach["lanAttachState"] == "OUT-OF-SYNC" or attach["lanAttachState"] == "PENDING"):
                    deployed = False
                elif attach_state and (attach["lanAttachState"] == "IN-SYNC" or attach["lanAttachState"] == "DEPLOYED"):
                    deployed = True

                if bool(deployed):
                    dep_net = attach["networkName"]

                sn = attach["switchSerialNo"]
                vlan = attach.get("vlanId")
                self.have_attach_state[(attach["networkName"], sn)] = (attach_state, attach["lanAttachState"])

                ports = ""
                if attach["portNames"]:
                    named_port_entries = re.findall(r"(\S+)\(([^)]*)\)", attach["portNames"])
                    if named_port_entries:
                        residual_ports = re.sub(r"\S+\([^)]*\)", "", attach["portNames"]).strip()
                        non_tor_port_lists = []
                        for switch_name, port_list in named_port_entries:
                            switch_details = self.logical_name_inventory.get(switch_name.lower(), {})
                            role = switch_details.get("switchRole", "").lower()
                            if role == "tor":
                                torlist.append({"switch": switch_name, "torPorts": port_list})
                            else:
                                non_tor_port_lists.append(port_list)

                        if residual_ports:
                            ports = residual_ports
                        elif non_tor_port_lists:
                            ports = self.merge_port_lists(non_tor_port_lists)

                        if torlist:
                            attach.update({"torports": torlist})
                    else:
                        ports = attach["portNames"]

                # The deletes and updates below are done to update the incoming dictionary format to
                # match to what the outgoing payload requirements mandate.
                # Ex: 'vlanId' in the attach section of incoming payload needs to be changed to 'vlan'
                # on the attach section of outgoing payload.

                if "vlanId" in attach:
                    del attach["vlanId"]
                del attach["switchSerialNo"]
                del attach["switchName"]
                del attach["switchRole"]
                del attach["ipAddress"]
                del attach["lanAttachState"]
                del attach["isLanAttached"]
                del attach["fabricName"]
                del attach["portNames"]
                del attach["switchDbId"]
                del attach["networkId"]

                if "displayName" in attach.keys():
                    del attach["displayName"]
                if "interfaceGroups" in attach.keys():
                    del attach["interfaceGroups"]

                attach.update({"fabric": self.fabric})
                attach.update({"vlan": vlan})
                attach.update({"serialNumber": sn})
                attach.update({"deployment": deploy})
                attach.update({"extensionValues": ""})
                # Preserve instanceValues from NDFC so diff can honor sviEnabled.
                # NDFC returns null for unattached switches; normalize to "".
                raw_inst = attach.get("instanceValues")
                attach.update({"instanceValues": raw_inst if raw_inst else ""})
                attach.update({"freeformConfig": attach.get("freeformConfig", "")})
                attach.update({"isAttached": attach_state})
                attach.update({"dot1QVlan": 0})
                attach.update({"detachSwitchPorts": ""})
                attach.update({"switchPorts": ports})
                attach.update({"untagged": False})
                attach.update({"is_deploy": deployed})

            if dep_net:
                dep_networks.append(dep_net)

        have_attach = net_attach_objects["DATA"]

        if dep_networks:
            have_deploy.update({"networkNames": ",".join(dep_networks)})

        # Build mapping for multicluster deploy payload transformation
        # network_to_sns: {networkName: [sn1, sn2, ...]}
        network_to_sns = {}

        for net_attach in have_attach:
            network_name = net_attach.get("networkName")
            if not network_name:
                continue

            lan_attach_list = net_attach.get("lanAttachList", [])
            for attach in lan_attach_list:
                serial = attach.get("serialNumber")
                if not serial:
                    continue

                # Build network_to_sns mapping
                if network_name not in network_to_sns:
                    network_to_sns[network_name] = []
                if serial not in network_to_sns[network_name]:
                    network_to_sns[network_name].append(serial)

        self._overlay_have_freeform_from_switch_details(have_attach, network_to_sns)

        self.have_create = have_create
        self.have_attach = have_attach
        self.have_attach_by_name = {a["networkName"]: a for a in have_attach}
        self.have_deploy = have_deploy
        self.network_to_sns = network_to_sns

        msg = "self.have_create: "
        msg += f"{json.dumps(self.have_create, indent=4)}"
        self.log.debug(msg)

        msg = "self.have_attach: "
        msg += f"{self.have_attach}"
        self.log.debug(msg)

        msg = "self.have_deploy: "
        msg += f"{json.dumps(self.have_deploy, indent=4)}"
        self.log.debug(msg)

    def get_want(self):
        caller = inspect.stack()[1][3]

        msg = "ENTERED. "
        msg += f"caller: {caller}. "
        self.log.debug(msg)

        want_create = []
        want_attach = []
        want_deploy = {}

        all_networks = ""

        if not self.config:
            return

        for net in self.validated:
            net_attach = {}
            networks = []

            net_deploy = net.get("deploy", True)

            want_create.append(self.update_create_params(net))
            if net.get("display_name"):
                self.__dict__.setdefault("explicit_display_names", set()).add(net["net_name"])

            if not net.get("attach"):
                continue
            for attach in net["attach"]:
                deploy = net_deploy

                result = self.update_attach_params(attach, net["net_name"], deploy)

                networks.append(result)

            if networks:
                self.normalize_vpc_torports(networks)
                for attch in net["attach"]:
                    for ip, ser in self.ip_sn.items():
                        if ser == attch["serialNumber"]:
                            ip_address = ip
                            break
                    # deploy = attch["deployment"]
                    is_vpc = self.inventory_data[ip_address].get("isVpcConfigured")
                    if is_vpc is True:
                        peer_found = False
                        peer_ser = self.inventory_data[ip_address].get("peerSerialNumber")
                        for network in networks:
                            if peer_ser == network["serialNumber"]:
                                peer_found = True
                                break
                        if not peer_found:
                            msg = "Switch {0} in fabric {1} is configured for vPC, " "please attach the peer switch also to network".format(
                                ip_address, self.fabric
                            )
                            self.module.fail_json(msg=msg)
                            # This code add the peer switch in vpc cases automatically
                            # As of now UI return error in such cases. Uncomment this if
                            # UI behaviour changes
                            # attach_dict = dict(ip_address="", ports=[], deploy=True)
                            # for ip, ser in self.ip_sn.items():
                            #     if ser == peer_ser:
                            #         ip_addr = ip
                            #         break
                            # attach_dict.update({"ip_address": ip_addr})
                            # networks.append(
                            #     self.update_attach_params(
                            #         attach_dict, net["net_name"], deploy
                            #     )
                            # )
                net_attach.update({"networkName": net["net_name"]})
                net_attach.update({"lanAttachList": networks})
                net_attach.update({"vlan_id": net.get("vlan_id") or 0})
                want_attach.append(net_attach)

            all_networks += net["net_name"] + ","

        if all_networks:
            want_deploy.update({"networkNames": all_networks[:-1]})

        self.want_create = want_create
        self.want_create_names = {net["networkName"] for net in want_create}
        self.want_attach = want_attach
        self.want_deploy = want_deploy

        msg = "self.want_create: "
        msg += f"{json.dumps(self.want_create, indent=4)}"
        self.log.debug(msg)

        msg = "self.want_attach: "
        msg += f"{json.dumps(self.want_attach, indent=4)}"
        self.log.debug(msg)

        msg = "self.want_deploy: "
        msg += f"{json.dumps(self.want_deploy, indent=4)}"
        self.log.debug(msg)

    def get_diff_delete(self):
        caller = inspect.stack()[1][3]

        msg = "ENTERED. "
        msg += f"caller: {caller}. "
        self.log.debug(msg)

        diff_detach = []
        diff_undeploy = {}
        diff_delete = {}

        all_nets = ""

        if self.config:
            have_create_names = {have_c["networkName"] for have_c in self.have_create}
            have_attach_by_name = {}
            for attach in self.have_attach:
                have_attach_by_name.setdefault(attach["networkName"], attach)

            for want_c in self.want_create:
                if want_c["networkName"] not in have_create_names:
                    continue

                network_name = want_c["networkName"]
                diff_delete.update({network_name: "DEPLOYED"})

                have_a = have_attach_by_name.get(network_name)

                if not have_a:
                    continue

                to_del = []
                atch_h = have_a["lanAttachList"]
                for a_h in atch_h:
                    # Only add to diff_detach if actually attached
                    if a_h["isAttached"]:
                        del a_h["isAttached"]
                        a_h.update({"deployment": False})
                        to_del.append(a_h)

                if to_del:
                    have_a.update({"lanAttachList": to_del})
                    diff_detach.append(have_a)
                    all_nets += have_a["networkName"] + ","
            if all_nets:
                diff_undeploy.update({"networkNames": all_nets[:-1]})

        else:
            for have_a in self.have_attach:
                network_name = have_a["networkName"]
                diff_delete.update({network_name: "DEPLOYED"})

                to_del = []
                atch_h = have_a["lanAttachList"]
                for a_h in atch_h:
                    # Only add to diff_detach if actually attached
                    if a_h["isAttached"]:
                        del a_h["isAttached"]
                        a_h.update({"deployment": False})
                        to_del.append(a_h)

                if to_del:
                    have_a.update({"lanAttachList": to_del})
                    diff_detach.append(have_a)
                    all_nets += have_a["networkName"] + ","

            if all_nets:
                diff_undeploy.update({"networkNames": all_nets[:-1]})

        self.diff_detach = diff_detach
        self.diff_undeploy = diff_undeploy
        self.diff_delete = diff_delete

        msg = "self.diff_detach: "
        msg += f"{json.dumps(self.diff_detach, indent=4)}"
        self.log.debug(msg)

        msg = "self.diff_undeploy: "
        msg += f"{json.dumps(self.diff_undeploy, indent=4)}"
        self.log.debug(msg)

        msg = "self.diff_delete: "
        msg += f"{json.dumps(self.diff_delete, indent=4)}"
        self.log.debug(msg)

    def get_diff_override(self):
        caller = inspect.stack()[1][3]

        msg = "ENTERED. "
        msg += f"caller: {caller}. "
        self.log.debug(msg)

        all_nets = ""
        diff_delete = {}

        warn_msg = self.get_diff_replace()

        diff_create = self.diff_create
        diff_attach = self.diff_attach
        diff_detach = self.diff_detach
        diff_deploy = self.diff_deploy
        diff_undeploy = self.diff_undeploy

        want_create_names = {net["networkName"] for net in self.want_create}

        for have_a in self.have_attach:
            # This block will take care of deleting all the networks that are only present on ND but not on playbook
            # The "if not found" block will go through all attachments under those networks and update them so that
            # they will be detached and also the network name will be added to delete payload.

            found = have_a["networkName"] in want_create_names

            to_del = []
            if not found:
                network_name = have_a["networkName"]

                atch_h = have_a["lanAttachList"]
                for a_h in atch_h:
                    # Only add to diff_detach if actually attached
                    if a_h["isAttached"]:
                        del a_h["isAttached"]
                        a_h.update({"deployment": False})
                        to_del.append(a_h)

                if to_del:
                    have_a.update({"lanAttachList": to_del})
                    diff_detach.append(have_a)
                    all_nets += have_a["networkName"] + ","

                # The following is added just to help in deletion, we need to wait for detach transaction to complete
                # before attempting to delete the network.
                diff_delete.update({network_name: "DEPLOYED"})

        if all_nets:
            diff_undeploy.update({"networkNames": all_nets[:-1]})

        self.diff_create = diff_create
        self.diff_attach = diff_attach
        self.diff_deploy = diff_deploy
        self.diff_undeploy = diff_undeploy
        self.diff_delete = diff_delete
        self.diff_detach = diff_detach

        return warn_msg

    def get_diff_replace(self):
        caller = inspect.stack()[1][3]

        msg = "ENTERED. "
        msg += f"caller: {caller}. "
        self.log.debug(msg)

        all_nets = ""

        warn_msg = self.get_diff_merge(replace=True)
        diff_create = self.diff_create
        diff_attach = self.diff_attach
        diff_deploy = self.diff_deploy

        diff_attach_by_name = {}
        for entry in diff_attach:
            diff_attach_by_name.setdefault(entry["networkName"], entry)
        want_create_names = {net["networkName"] for net in self.want_create}
        want_attach_by_name = {}
        for entry in self.want_attach:
            want_attach_by_name.setdefault(entry["networkName"], entry)

        for have_a in self.have_attach:
            r_net_list = []
            h_in_w = False
            # Switches where a surviving PVLAN secondary keeps this primary attached.
            pvlan_keep = getattr(self, "pvlan_keep", {}).get(have_a["networkName"], set())
            want_a = want_attach_by_name.get(have_a["networkName"])
            if want_a is not None:
                # This block will take care of deleting any attachments that are present only on DCNM
                # but, not on the playbook. In this case, the playbook will have a network and few attaches under it,
                # but, the attaches may be different to what the ND has for the same network.
                h_in_w = True
                atch_h = have_a["lanAttachList"]
                atch_w = want_a.get("lanAttachList")

                for a_h in atch_h:
                    if not a_h["isAttached"]:
                        continue
                    a_match = False

                    if atch_w:
                        for a_w in atch_w:
                            if a_h["serialNumber"] == a_w["serialNumber"]:
                                # Have is already in diff, no need to continue looking for it.
                                a_match = True
                                break
                    if not a_match and a_h["serialNumber"] not in pvlan_keep:
                        del a_h["isAttached"]
                        a_h.update({"deployment": False})
                        r_net_list.append(a_h)

            if not h_in_w:
                # This block will take care of deleting all the attachments which are in ND but
                # are not mentioned in the playbook. The playbook just has the network, but, does not have any attach
                # under it.
                if have_a["networkName"] in want_create_names:
                    atch_h = have_a["lanAttachList"]
                    for a_h in atch_h:
                        if not a_h["isAttached"] or a_h["serialNumber"] in pvlan_keep:
                            continue
                        del a_h["isAttached"]
                        a_h.update({"deployment": False})
                        r_net_list.append(a_h)

            if r_net_list:
                d_attach = diff_attach_by_name.get(have_a["networkName"])
                if d_attach is not None:
                    d_attach["lanAttachList"].extend(r_net_list)
                else:
                    r_net_dict = {
                        "networkName": have_a["networkName"],
                        "lanAttachList": r_net_list,
                    }
                    diff_attach.append(r_net_dict)
                    diff_attach_by_name[have_a["networkName"]] = r_net_dict
                    all_nets += have_a["networkName"] + ","

        if all_nets:
            # If the playbook sets the deploy key to False, then we need to remove the network from the deploy list.
            no_deploy_nets = self.get_no_deploy_net_names()
            all_nets = ",".join(net for net in all_nets[:-1].split(",") if net not in no_deploy_nets)

        if not all_nets:
            self.diff_create = diff_create
            self.diff_attach = diff_attach
            self.diff_deploy = diff_deploy
            return warn_msg

        if not self.diff_deploy:
            diff_deploy.update({"networkNames": all_nets})
        else:
            nets = self.diff_deploy["networkNames"] + "," + all_nets
            diff_deploy.update({"networkNames": nets})

        self.diff_create = diff_create
        self.diff_attach = diff_attach
        self.diff_deploy = diff_deploy
        return warn_msg

    def get_diff_merge(self, replace=False):
        caller = inspect.stack()[1][3]

        msg = "ENTERED. "
        msg += f"caller: {caller}. "
        msg += f"replace == {replace}"
        self.log.debug(msg)

        #
        # Special cases:
        # 1. Update gateway on an existing network:
        #    We need to use the network_update API with PUT method to update the nw with new gw.
        #    attach logic remains same, but, we need to re-deploy the network in any case to reflect the new gw.
        # 2. Update vlan-id on an existing network:
        #    This change will only affect new attachments of the same network.
        # 3. Auto generate networkId if its not mentioned by user:
        #    In this case, we need to query the ND to get a usable ID and use it in the payload.
        #    And also, any such network create requests need to be pushed individually(not bulk op).

        diff_create = []
        diff_create_update = []
        diff_create_quick = []
        diff_attach = []
        diff_deploy = {}
        prev_net_id_fetched = None

        gw_changed = {}
        tg_changed = {}
        warn_msg = None
        l2only_changed = {}
        vn_changed = {}
        intdesc_changed = {}
        mtu_changed = {}
        arpsup_changed = {}
        dhcp_servers_changed = {}
        dhcp_loopback_changed = {}
        multicast_group_address_changed = {}
        gwv6_changed = {}
        sec_gw1_changed = {}
        sec_gw2_changed = {}
        sec_gw3_changed = {}
        sec_gw4_changed = {}
        trm_en_changed = {}
        rt_both_changed = {}
        l3gw_onbd_changed = {}
        net_name_changed = {}
        nf_en_changed = {}
        intvlan_nfmon_changed = {}
        vlan_nfmon_changed = {}
        xconnect_changed = {}
        ipv4_acl_in_changed = {}

        have_create_by_name = {}
        for have in self.have_create:
            have_create_by_name.setdefault(have["networkName"], have)

        for want_c in self.want_create:
            have_c = have_create_by_name.get(want_c["networkName"])
            found = have_c is not None
            if found:
                (
                    diff,
                    gw_chg,
                    tg_chg,
                    warn_msg,
                    l2only_chg,
                    vn_chg,
                    idesc_chg,
                    mtu_chg,
                    arpsup_chg,
                    dhcp_servers_chg,
                    dhcp_loopbk_chg,
                    mcast_grp_chg,
                    gwv6_chg,
                    sec_gw1_chg,
                    sec_gw2_chg,
                    sec_gw3_chg,
                    sec_gw4_chg,
                    trm_en_chg,
                    rt_both_chg,
                    l3gw_onbd_chg,
                    net_name_chg,
                    nf_en_chg,
                    intvlan_nfmon_chg,
                    vlan_nfmon_chg,
                    xconnect_chg,
                    ipv4_acl_in_chg,
                ) = self.diff_for_create(want_c, have_c)

                gw_changed.update({want_c["networkName"]: gw_chg})
                tg_changed.update({want_c["networkName"]: tg_chg})
                l2only_changed.update({want_c["networkName"]: l2only_chg})
                vn_changed.update({want_c["networkName"]: vn_chg})
                intdesc_changed.update({want_c["networkName"]: idesc_chg})
                mtu_changed.update({want_c["networkName"]: mtu_chg})
                arpsup_changed.update({want_c["networkName"]: arpsup_chg})
                dhcp_servers_changed.update({want_c["networkName"]: dhcp_servers_chg})
                dhcp_loopback_changed.update({want_c["networkName"]: dhcp_loopbk_chg})
                if self.is_ms_fabric is False:
                    multicast_group_address_changed.update({want_c["networkName"]: mcast_grp_chg})
                gwv6_changed.update({want_c["networkName"]: gwv6_chg})
                sec_gw1_changed.update({want_c["networkName"]: sec_gw1_chg})
                sec_gw2_changed.update({want_c["networkName"]: sec_gw2_chg})
                sec_gw3_changed.update({want_c["networkName"]: sec_gw3_chg})
                sec_gw4_changed.update({want_c["networkName"]: sec_gw4_chg})
                trm_en_changed.update({want_c["networkName"]: trm_en_chg})
                rt_both_changed.update({want_c["networkName"]: rt_both_chg})
                l3gw_onbd_changed.update({want_c["networkName"]: l3gw_onbd_chg})
                net_name_changed.update({want_c["networkName"]: net_name_chg})
                nf_en_changed.update({want_c["networkName"]: nf_en_chg})
                intvlan_nfmon_changed.update({want_c["networkName"]: intvlan_nfmon_chg})
                vlan_nfmon_changed.update({want_c["networkName"]: vlan_nfmon_chg})
                xconnect_changed.update({want_c["networkName"]: xconnect_chg})
                ipv4_acl_in_changed.update({want_c["networkName"]: ipv4_acl_in_chg})
                if diff:
                    diff_create_update.append(diff)
            if not found:
                net_id = want_c.get("networkId", None)

                if not net_id:
                    # networkId(VNI-id) is not provided by user.
                    # Need to query ND to fetch next available networkId and use it here.

                    method = "POST"

                    attempt = 0
                    while attempt < 10:
                        attempt += 1
                        path = self.paths["GET_NET_ID"].format(self.fabric)
                        if self.dcnm_version > 11:
                            net_id_obj = dcnm_send(self.module, "GET", path)
                        else:
                            net_id_obj = dcnm_send(self.module, method, path)

                        missing_fabric, not_ok = self.handle_response(net_id_obj, "query_dcnm")

                        if missing_fabric or not_ok:
                            msg1 = "Fabric {0} not present on DCNM".format(self.fabric)
                            msg2 = "Unable to generate networkId for network: {0} " "under fabric: {1}".format(want_c["networkName"], self.fabric)

                            self.module.fail_json(msg=msg1 if missing_fabric else msg2)

                        if not net_id_obj["DATA"]:
                            continue

                        if self.dcnm_version == 11:
                            net_id = net_id_obj["DATA"].get("segmentId")
                        elif self.dcnm_version >= 12:
                            net_id = net_id_obj["DATA"].get("l2vni")
                        else:
                            msg = "Unsupported ND version: version {0}".format(self.dcnm_version)
                            self.module.fail_json(msg)

                        if net_id != prev_net_id_fetched:
                            want_c.update({"networkId": net_id})
                            prev_net_id_fetched = net_id
                            break

                    if not net_id:
                        self.module.fail_json(
                            msg="Unable to generate networkId for network: {0} " "under fabric: {1}".format(want_c["networkName"], self.fabric)
                        )

                    create_path = self.paths["GET_NET"].format(self.fabric)
                    diff_create_quick.append(want_c)

                    if self.module.check_mode:
                        continue

                    resp = dcnm_send(self.module, method, create_path, json.dumps(want_c))
                    self.result["response"].append(resp)
                    fail, self.result["changed"] = self.handle_response(resp, "create")
                    if fail:
                        self.failure(resp)

                else:
                    diff_create.append(want_c)

        # Every existing entry for a name is processed, so keep them all in order.
        have_attach_matches = {}
        for have in self.have_attach:
            have_attach_matches.setdefault(have["networkName"], []).append(have)

        # Check for deployment needed due to configuration changes (without attachment changes)
        all_nets = []
        for want_a in self.want_attach:
            dep_net = ""
            found = False
            for have_a in have_attach_matches.get(want_a["networkName"], []):
                found = True
                diff, net = self.diff_for_attach_deploy(
                    want_a["lanAttachList"],
                    have_a["lanAttachList"],
                    replace,
                    network_vlan=want_a.get("vlan_id") or 0,
                )

                if diff:
                    base = want_a.copy()
                    del base["lanAttachList"]
                    base.pop("vlan_id", None)
                    base.update({"lanAttachList": diff})
                    diff_attach.append(base)
                    if net:
                        dep_net = want_a["networkName"]
                else:
                    # Check if any configuration changes require deployment
                    network_name = want_a["networkName"]

                    if (
                        net
                        or gw_changed.get(want_a["networkName"], False)
                        or tg_changed.get(want_a["networkName"], False)
                        or l2only_changed.get(want_a["networkName"], False)
                        or vn_changed.get(want_a["networkName"], False)
                        or intdesc_changed.get(want_a["networkName"], False)
                        or mtu_changed.get(want_a["networkName"], False)
                        or arpsup_changed.get(want_a["networkName"], False)
                        or dhcp_servers_changed.get(want_a["networkName"], False)
                        or dhcp_loopback_changed.get(want_a["networkName"], False)
                        or multicast_group_address_changed.get(want_a["networkName"], False)
                        or gwv6_changed.get(want_a["networkName"], False)
                        or sec_gw1_changed.get(want_a["networkName"], False)
                        or sec_gw2_changed.get(want_a["networkName"], False)
                        or sec_gw3_changed.get(want_a["networkName"], False)
                        or sec_gw4_changed.get(want_a["networkName"], False)
                        or trm_en_changed.get(want_a["networkName"], False)
                        or rt_both_changed.get(want_a["networkName"], False)
                        or l3gw_onbd_changed.get(want_a["networkName"], False)
                        or net_name_changed.get(want_a["networkName"], False)
                        or nf_en_changed.get(want_a["networkName"], False)
                        or intvlan_nfmon_changed.get(want_a["networkName"], False)
                        or vlan_nfmon_changed.get(want_a["networkName"], False)
                        or xconnect_changed.get(want_a["networkName"], False)
                        or ipv4_acl_in_changed.get(want_a["networkName"], False)
                    ):
                        dep_net = want_a["networkName"]

            if not found and want_a.get("lanAttachList"):
                atch_list = []
                for attach in want_a["lanAttachList"]:
                    # Saftey check
                    if attach.get("isAttached"):
                        if attach.get("torports"):
                            torconfig_list = []
                            for tor_w in attach["torports"]:
                                torconfig_list.append(tor_w["switch"] + "(" + tor_w["torPorts"] + ")")
                            attach.update({"torPorts": " ".join(torconfig_list)})
                        del attach["torports"]
                        del attach["isAttached"]
                        atch_list.append(attach)
                if atch_list:
                    base = want_a.copy()
                    del base["lanAttachList"]
                    base.pop("vlan_id", None)
                    base.update({"lanAttachList": atch_list})
                    diff_attach.append(base)
                    if bool(attach["is_deploy"]):
                        dep_net = want_a["networkName"]
                for atch in atch_list:
                    atch["deployment"] = True

            if dep_net:
                all_nets.append(dep_net)

        modified_all_nets = copy.deepcopy(all_nets)
        if all_nets:
            # If the playbook sets the deploy key to False, then we need to remove the network from the deploy list.
            no_deploy_nets = self.get_no_deploy_net_names()
            modified_all_nets = list(set(net for net in all_nets if net not in no_deploy_nets))
            final_count = len(modified_all_nets)

        if modified_all_nets:
            diff_deploy.update({"networkNames": ",".join(modified_all_nets)})

        self.diff_create = diff_create
        self.diff_create_update = diff_create_update
        self.diff_attach = diff_attach
        self.diff_deploy = diff_deploy
        self.diff_create_quick = diff_create_quick

        # Note: network_sn_attach_map is now built from have_attach (in get_have)
        # and want_attach (in get_want), similar to how VRF module handles it.
        # This ensures serials are available for networks with config-only changes.

        return warn_msg

    def populate_sn_maps_from_diffs(self):
        """
        Populate network serial maps from diff structures after diff calculation.

        This ensures maps contain ONLY switches that need deploy/undeploy operations:
        - Switches in diff_attach → network_sn_attach_map (for deploy)
        - Switches in diff_detach → network_sn_detach_map (for undeploy)
        - Config-only changes (diff_create_update) → Add all attached switches from have_attach

        This approach ensures:
        - New attachments: Deploy only to newly attached switches
        - Detachments: Undeploy only from detached switches
        - Config changes: Deploy to all currently attached switches
        - Mixed operations: Correct switch selection for each operation type
        """
        caller = inspect.stack()[1][3]

        msg = "ENTERED. "
        msg += f"caller: {caller}."
        self.log.debug(msg)

        # Clear existing maps to ensure clean state
        self.network_sn_attach_map.clear()
        self.network_sn_detach_map.clear()

        msg = "Cleared network_sn_attach_map and network_sn_detach_map"
        self.log.debug(msg)

        # Step 2: Process diff_attach for attachments and detachments
        for attach_entry in self.diff_attach:
            network_name = attach_entry.get("networkName")
            if not network_name:
                continue

            for attach in attach_entry.get("lanAttachList", []):
                serial = attach.get("serialNumber")
                deployment = attach.get("deployment", True)
                affected_serials = {serial} if serial else set()
                if not deployment:
                    affected_serials.update(self.get_attachment_tor_serials(attach))

                if not affected_serials:
                    continue

                if deployment:
                    # Attachment or update operation
                    if network_name not in self.network_sn_attach_map:
                        self.network_sn_attach_map[network_name] = set()
                    self.network_sn_attach_map[network_name].update(affected_serials)

                    msg = (
                        f"Added serials {sorted(affected_serials)} to "
                        f"network_sn_attach_map[{network_name}] from diff_attach "
                        "(deployment:True)"
                    )
                    self.log.debug(msg)
                else:
                    # Detachment operation
                    if network_name not in self.network_sn_detach_map:
                        self.network_sn_detach_map[network_name] = set()
                    self.network_sn_detach_map[network_name].update(affected_serials)

                    msg = (
                        f"Added serials {sorted(affected_serials)} to "
                        f"network_sn_detach_map[{network_name}] from diff_attach "
                        "(deployment:False)"
                    )
                    self.log.debug(msg)

        # Step 3: Process diff_detach (from DELETE/OVERRIDE states)
        for detach_entry in self.diff_detach:
            network_name = detach_entry.get("networkName")
            if not network_name:
                continue

            if network_name not in self.network_sn_detach_map:
                self.network_sn_detach_map[network_name] = set()

            for attach in detach_entry.get("lanAttachList", []):
                serial = attach.get("serialNumber")
                affected_serials = {serial} if serial else set()
                affected_serials.update(self.get_attachment_tor_serials(attach))
                if affected_serials:
                    self.network_sn_detach_map[network_name].update(affected_serials)

                    msg = (
                        f"Added serials {sorted(affected_serials)} to "
                        f"network_sn_detach_map[{network_name}] from diff_detach"
                    )
                    self.log.debug(msg)

        # Step 4: Handle config-only changes
        # If there are network updates (config changes) but no attachment changes,
        # we need to deploy to ALL currently attached switches

        config_changed_networks = set()

        # Check diff_create_update for network configuration changes
        for network_update in self.diff_create_update:
            network_name = network_update.get("networkName")
            if network_name:
                config_changed_networks.add(network_name)

        # Also check networks in diff_deploy that aren't already in config_changed_networks
        # This covers both config-only changes AND mixed operations (config + attachment changes)
        if self.diff_deploy:
            deploy_networks = self.diff_deploy.get("networkNames", "").split(",")
            for network_name in deploy_networks:
                network_name = network_name.strip()
                if network_name:
                    config_changed_networks.add(network_name)

        # For each network with config changes, add all attached switches
        for network_name in config_changed_networks:
            # Find this network in have_attach using O(1) lookup
            have_network = self.have_attach_by_name.get(network_name)
            if not have_network:
                continue

            # Initialize map entry if needed
            if network_name not in self.network_sn_attach_map:
                self.network_sn_attach_map[network_name] = set()

            # Add all attached switches, excluding any in detach_map
            for attach in have_network.get("lanAttachList", []):
                serial = attach.get("serialNumber")
                is_attached = attach.get("isAttached", False)

                if serial and is_attached:
                    # Check if this switch is being detached
                    if serial not in self.network_sn_detach_map.get(network_name, set()):
                        self.network_sn_attach_map[network_name].add(serial)

                        msg = f"Added serial {serial} to network_sn_attach_map[{network_name}] for config change (isAttached:True, not in detach_map)"
                        self.log.debug(msg)

        # Handle undeploy operations: Use diff_undeploy if available, or diff_delete for DELETE state
        # This is critical for DELETE/OVERRIDE states where detachments may be in any state (not just isAttached)
        # diff_detach only contains isAttached switches, but undeploy needs ALL (pending, failed, out-of-sync, etc.)

        # Determine which networks need undeploy
        undeploy_networks = []
        if self.diff_undeploy:
            # Normal case: networks in diff_undeploy
            undeploy_networks = [n.strip() for n in self.diff_undeploy.get("networkNames", "").split(",") if n.strip()]
        elif self.diff_delete:
            # DELETE state with no isAttached attachments (all PENDING): use diff_delete
            # This handles the case where attachments are in PENDING state and won't be in diff_undeploy
            undeploy_networks = list(self.diff_delete.keys())

        for network_name in undeploy_networks:
            # Initialize detach_map if needed
            if network_name not in self.network_sn_detach_map:
                self.network_sn_detach_map[network_name] = set()

            # Get ALL switches from have_attach using O(1) lookup
            # This ensures undeploy happens for all attachment states
            have_entry = self.have_attach_by_name.get(network_name)
            if have_entry:
                for attach in have_entry.get("lanAttachList", []):
                    serial = attach.get("serialNumber")
                    affected_serials = {serial} if serial else set()
                    affected_serials.update(self.get_attachment_tor_serials(attach))
                    if affected_serials:
                        # Add ALL switches, regardless of isAttached state
                        # This fixes the bug where pending/failed switches were excluded
                        self.network_sn_detach_map[network_name].update(affected_serials)

                        msg = (
                            f"Added serials {sorted(affected_serials)} to "
                            f"network_sn_detach_map[{network_name}] from have_attach "
                            "for undeploy (all states)"
                        )
                        self.log.debug(msg)

        msg = "Final network_sn_attach_map: "
        msg += f"{json.dumps({k: list(v) for k, v in self.network_sn_attach_map.items()}, indent=4)}"
        self.log.debug(msg)

        msg = "Final network_sn_detach_map: "
        msg += f"{json.dumps({k: list(v) for k, v in self.network_sn_detach_map.items()}, indent=4)}"
        self.log.debug(msg)

    def format_diff(self):

        diff = []

        diff_create = copy.deepcopy(self.diff_create)
        diff_create_quick = copy.deepcopy(self.diff_create_quick)
        diff_create_update = copy.deepcopy(self.diff_create_update)
        diff_attach = copy.deepcopy(self.diff_attach)
        diff_detach = copy.deepcopy(self.diff_detach)
        diff_deploy = self.diff_deploy["networkNames"].split(",") if self.diff_deploy else []
        diff_undeploy = self.diff_undeploy["networkNames"].split(",") if self.diff_undeploy else []

        diff_create.extend(diff_create_quick)
        diff_create.extend(diff_create_update)
        diff_attach.extend(diff_detach)
        diff_deploy.extend(diff_undeploy)

        for want_d in diff_create:

            found_a = next(
                (net for net in diff_attach if net["networkName"] == want_d["networkName"]),
                None,
            )

            found_c = want_d

            json_to_dict = json.loads(found_c["networkTemplateConfig"])

            found_c.update({"net_name": found_c["networkName"]})
            found_c.update({"vrf_name": found_c.get("vrf", "NA")})
            found_c.update({"net_id": found_c["networkId"]})
            found_c.update({"vlan_id": json_to_dict.get("vlanId", "")})
            found_c.update({"gw_ip_subnet": json_to_dict.get("gatewayIpAddress", "")})
            found_c.update({"net_template": found_c["networkTemplate"]})
            found_c.update({"net_extension_template": found_c["networkExtensionTemplate"]})
            found_c.update({"is_l2only": json_to_dict.get("isLayer2Only", False)})
            found_c.update({"vlan_name": json_to_dict.get("vlanName", "")})
            found_c.update({"int_desc": json_to_dict.get("intfDescription", "")})
            found_c.update({"mtu_l3intf": json_to_dict.get("mtu", "")})
            found_c.update({"arp_suppress": json_to_dict.get("suppressArp", False)})
            found_c.update({"dhcp_servers": json_to_dict.get("dhcpServers", "")})
            found_c.update({"dhcp_loopback_id": json_to_dict.get("loopbackId", "")})
            found_c.update({"multicast_group_address": json_to_dict.get("mcastGroup", "")})
            found_c.update({"gw_ipv6_subnet": json_to_dict.get("gatewayIpV6Address", "")})
            found_c.update({"secondary_ip_gw1": json_to_dict.get("secondaryGW1", "")})
            found_c.update({"secondary_ip_gw2": json_to_dict.get("secondaryGW2", "")})
            found_c.update({"secondary_ip_gw3": json_to_dict.get("secondaryGW3", "")})
            found_c.update({"secondary_ip_gw4": json_to_dict.get("secondaryGW4", "")})
            found_c.update({"trm_enable": json_to_dict.get("trmEnabled", False)})
            found_c.update({"route_target_both": json_to_dict.get("rtBothAuto", False)})
            found_c.update({"l3gw_on_border": json_to_dict.get("enableL3OnBorder", False)})
            found_c.update({"net_name": json_to_dict.get("networkName", False)})
            if self.dcnm_version > 11:
                found_c.update({"netflow_enable": json_to_dict.get("ENABLE_NETFLOW", False)})
                found_c.update({"intfvlan_nf_monitor": json_to_dict.get("SVI_NETFLOW_MONITOR", "")})
                found_c.update({"vlan_nf_monitor": json_to_dict.get("VLAN_NETFLOW_MONITOR", "")})
            if "xconnect" in json_to_dict:
                found_c.update({"xconnect": json_to_dict["xconnect"]})
            if self._has_ipv4_acl_in(json_to_dict):
                found_c.update({"ipv4_acl_in": self._get_ipv4_acl_in(json_to_dict)})
            found_c.update({"attach": []})

            pvlan_type = self.pvlan_type_of(found_c)
            found_c.pop("type", None)
            primary_id = found_c.pop("primaryNetworkId", None)
            if pvlan_type:
                found_c.update({"pvlan_type": pvlan_type.lower()})
                if pvlan_type != "Primary":
                    found_c.update({"pvlan_primary": self.pvlan_name_for_id(primary_id)})

            del found_c["fabric"]
            del found_c["networkName"]
            del found_c["networkId"]
            del found_c["networkTemplate"]
            del found_c["networkExtensionTemplate"]
            del found_c["networkTemplateConfig"]
            del found_c["vrf"]

            if diff_deploy and found_c["net_name"] in diff_deploy:
                diff_deploy.remove(found_c["net_name"])
            if not found_a:
                diff.append(found_c)
                continue

            attach = found_a["lanAttachList"]

            for a_w in attach:
                attach_d = {}
                detach_d = {}

                for k, v in self.ip_sn.items():
                    if v == a_w["serialNumber"]:
                        attach_d.update({"ip_address": k})
                        break
                if a_w["detachSwitchPorts"]:
                    detach_d.update({"ip_address": attach_d["ip_address"]})
                    detach_d.update({"ports": a_w["detachSwitchPorts"]})
                    detach_d.update({"deploy": False})
                    found_c["attach"].append(detach_d)
                attach_d.update({"ports": a_w["switchPorts"]})
                attach_d.update({"deploy": a_w["deployment"]})
                if a_w.get("vlan"):
                    attach_d.update({"vlan_id": a_w["vlan"]})
                attach_d.update({"freeform_config": a_w.get("freeformConfig") or ""})
                inst_raw = a_w.get("instanceValues") or ""
                if inst_raw:
                    try:
                        inst_dict = json.loads(inst_raw)
                    except (json.JSONDecodeError, TypeError):
                        inst_dict = {}
                    if "sviEnabled" in inst_dict:
                        attach_d.update({"svi_enabled": inst_dict["sviEnabled"] == "true"})
                torports = self.get_attachment_torports_string(a_w)
                if torports:
                    attach_d.update({"tor_ports": torports})
                found_c["attach"].append(attach_d)

            diff.append(found_c)

            diff_attach.remove(found_a)

        for vrf in diff_attach:
            new_attach_dict = {}
            new_attach_list = []
            attach = vrf["lanAttachList"]

            for a_w in attach:
                attach_d = {}
                detach_d = {}

                for k, v in self.ip_sn.items():
                    if v == a_w["serialNumber"]:
                        attach_d.update({"ip_address": k})
                        break
                if a_w["detachSwitchPorts"]:
                    detach_d.update({"ip_address": attach_d["ip_address"]})
                    detach_d.update({"ports": a_w["detachSwitchPorts"]})
                    detach_d.update({"deploy": False})
                    new_attach_list.append(detach_d)
                attach_d.update({"ports": a_w["switchPorts"]})
                attach_d.update({"deploy": a_w["deployment"]})
                if a_w.get("vlan"):
                    attach_d.update({"vlan_id": a_w["vlan"]})
                attach_d.update({"freeform_config": a_w.get("freeformConfig") or ""})
                inst_raw = a_w.get("instanceValues") or ""
                if inst_raw:
                    try:
                        inst_dict = json.loads(inst_raw)
                    except (json.JSONDecodeError, TypeError):
                        inst_dict = {}
                    if "sviEnabled" in inst_dict:
                        attach_d.update({"svi_enabled": inst_dict["sviEnabled"] == "true"})
                torports = self.get_attachment_torports_string(a_w)
                if torports:
                    attach_d.update({"tor_ports": torports})
                new_attach_list.append(attach_d)

            if new_attach_list:
                if diff_deploy and vrf["networkName"] in diff_deploy:
                    diff_deploy.remove(vrf["networkName"])
                new_attach_dict.update({"attach": new_attach_list})
                new_attach_dict.update({"net_name": vrf["networkName"]})
                diff.append(new_attach_dict)

        for net in diff_deploy:
            new_deploy_dict = {"net_name": net}
            diff.append(new_deploy_dict)

        self.diff_input_format = diff

    def get_diff_query(self):

        method = "GET"
        path = self.paths["GET_VRF"].format(self.fabric)

        vrf_objects = dcnm_send(self.module, method, path)

        missing_fabric, not_ok = self.handle_response(vrf_objects, "query_dcnm")

        if missing_fabric or not_ok:
            msg1 = "Fabric {0} not present on DCNM".format(self.fabric)
            msg2 = "Unable to find VRFs under fabric: {0}".format(self.fabric)

            self.module.fail_json(msg=msg1 if missing_fabric else msg2)
            return

        if self.config:
            query = []
            # The inventory read above lists VRF-scoped networks only. When it found
            # none, Layer 2 only networks are still looked up by name, but only
            # PVLAN networks are returned, so a regular query keeps its result.
            pvlan_only = not (self.have_create or self.have_attach)
            for want_c in self.want_create:
                # Query the Network
                item = {"parent": {}, "attach": []}
                path = self.paths["GET_NET_NAME"].format(self.fabric, want_c["networkName"])
                network = dcnm_send(self.module, method, path)

                if not network["DATA"]:
                    continue
                missing_network, not_ok = self.handle_response(network, "query_dcnm")
                if missing_network or not_ok:
                    continue

                net = network["DATA"]
                if pvlan_only and not self.pvlan_type_of(net):
                    continue
                if want_c["networkName"] == net["networkName"]:
                    item["parent"] = net
                    item["parent"]["networkTemplateConfig"] = json.loads(net["networkTemplateConfig"])

                    # Query the Attachment for the found Networks
                    path = self.paths["GET_NET_ATTACH"].format(self.fabric, want_c["networkName"])
                    net_attach_objects = dcnm_send(self.module, method, path)

                    if not net_attach_objects["DATA"]:
                        return

                    if self.fabric_type == "multicluster_parent":
                        net_attach_objects["DATA"] = sanitize_lan_attach_list(
                            net_attach_objects.get("DATA")
                        )

                    for net_attach in net_attach_objects["DATA"]:
                        if want_c["networkName"] == net_attach["networkName"]:
                            if not net_attach.get("lanAttachList"):
                                continue
                            attach_list = net_attach["lanAttachList"]

                            for attach in attach_list:
                                # append the attach network details
                                item["attach"].append(attach)
                            query.append(item)

        else:
            query = []
            path = self.paths["GET_NET"].format(self.fabric)
            networks = dcnm_send(self.module, method, path)

            if not networks["DATA"]:
                return

            for net in networks["DATA"]:
                item = {"parent": {}, "attach": []}
                # append the parent network details
                item["parent"] = net
                item["parent"]["networkTemplateConfig"] = json.loads(net["networkTemplateConfig"])

                # fetch the attachment for the network
                path = self.paths["GET_NET_ATTACH"].format(self.fabric, net["networkName"])
                net_attach_objects = dcnm_send(self.module, method, path)

                if not net_attach_objects["DATA"]:
                    return

                if self.fabric_type == "multicluster_parent":
                    net_attach_objects["DATA"] = sanitize_lan_attach_list(
                        net_attach_objects.get("DATA")
                    )

                for net_attach in net_attach_objects["DATA"]:
                    if not net_attach.get("lanAttachList"):
                        continue
                    attach_list = net_attach["lanAttachList"]

                    for attach in attach_list:
                        # append the attach network details
                        item["attach"].append(attach)
                    query.append(item)

        self.query = query

    def detach_and_deploy_for_del(self, net):
        method = "GET"

        payload_net = {}
        deploy_payload = {}
        payload_net["networkName"] = net["networkName"]
        payload_net["lanAttachList"] = []
        attach_list = net["switchList"]
        for atch in attach_list:
            payload_atch = {}
            if atch["lanAttachedState"].upper() == "PENDING":
                payload_atch["serialNumber"] = atch["serialNumber"]
                payload_atch["networkName"] = net["networkName"]
                payload_atch["fabric"] = net["fabric"]
                payload_atch["deployment"] = False
                payload_net["lanAttachList"].append(payload_atch)

                deploy_payload[atch["serialNumber"]] = net["networkName"]

        if payload_net["lanAttachList"]:
            payload = [payload_net]

            # Update the fabric name to specific fabric which the switches are part of.
            self.update_ms_fabric(payload)

            method = "POST"
            path = self.paths["GET_NET"].format(self.fabric) + "/attachments"

            resp = dcnm_send(self.module, method, path, json.dumps(payload))

            self.result["response"].append(resp)
            fail, dummy_changed = self.handle_response(resp, "attach")
            if fail:
                self.failure(resp)

        if not deploy_payload:
            return

        method = "POST"
        if self.deploy_mode == "switch" and self.fabric_type != "multicluster_parent":
            # Use switch-level deploy (undeploy operation for delete)
            self.deploy_network_switches(
                network_names=[net["networkName"]],
                is_rollback=False,
                is_undeploy=True
            )
        elif self.dcnm_version >= 12:
            # Version 12+: use resource-level deploy with SN:networkNames payload.
            path = self.paths["GET_NET"].format(self.fabric)
            deploy_path = path.replace(f"/fabrics/{self.fabric}/networks", "/networks/deploy")
            resp = dcnm_send(self.module, method, deploy_path, json.dumps(deploy_payload))
            if resp is not None:
                self.result["response"].append(resp)
                fail, dummy_changed = self.handle_response(resp, "deploy")
                if fail:
                    self.failure(resp)
        else:
            # Version < 12: use legacy /deployments path
            path = self.paths["GET_NET_SWITCH_DEPLOY"].format(self.fabric)
            resp = dcnm_send(self.module, method, path, json.dumps(deploy_payload))
            if resp is None:
                return

            self.result["response"].append(resp)
            fail, dummy_changed = self.handle_response(resp, "deploy")
            if fail:
                self.failure(resp)

    def wait_for_network_del_ready(self):
        """
        # Summary

        Wait for networks to reach a terminal state ready for deletion by checking networkStatus.

        Polls the GET /networks API once per retry iteration to check all networks.
        Terminal states (ready for deletion):
        - NA, OUT-OF-SYNC, FAILED: Can proceed with deletion
        - DEPLOYED, PENDING: Must wait

        ## Raises

        Calls fail_json if timeout is reached while waiting for network to reach terminal state.
        """
        caller = inspect.stack()[1][3]
        msg = "ENTERED. "
        msg += f"caller: {caller}"
        self.log.debug(msg)

        # Early return if no networks to wait for
        if not self.diff_delete:
            msg = "No networks in diff_delete, returning immediately."
            self.log.debug(msg)
            return True

        # Create a list of networks that still need to reach terminal state
        pending_networks = list(self.diff_delete.keys())
        network_count = len(pending_networks)
        base_timeout = max(network_count * 30, 500)
        retry_count = max(base_timeout // self.WAIT_TIME_FOR_DELETE_LOOP, 1)

        msg = f"Waiting for {len(pending_networks)} network(s) to reach terminal state. "
        msg += f"network_count: {network_count}, base_timeout: {base_timeout}s, retry_count: {retry_count}"
        self.log.debug(msg)

        method = "GET"
        path = self.paths["GET_NET"].format(self.fabric)

        while pending_networks and retry_count > 0:
            retry_count -= 1

            msg = f"Retry iteration, remaining: {retry_count}, pending networks: {len(pending_networks)}"
            self.log.debug(msg)

            # Make ONE API call to get all networks
            resp = dcnm_send(self.module, method, path)

            if resp.get("DATA") is None:
                time.sleep(self.WAIT_TIME_FOR_DELETE_LOOP)
                continue

            # Build a lookup dict for faster access: {networkName: networkData}
            networks_by_name = {net_data.get("networkName"): net_data for net_data in resp["DATA"]}

            # Check all pending networks in this response
            networks_to_remove = []
            for net in pending_networks:
                net_data = networks_by_name.get(net)

                if net_data is None:
                    # Network not found in response - it may have already been deleted
                    msg = f"Network {net} not found in GET /networks response, assuming already deleted"
                    self.log.debug(msg)
                    self.diff_delete.update({net: "NA"})
                    networks_to_remove.append(net)
                    continue

                network_status = net_data.get("networkStatus", "")

                msg = f"network: {net}, networkStatus: {network_status}"
                self.log.debug(msg)

                # Check if network is in a terminal state ready for deletion.
                # For a PVLAN network only NA is: OUT-OF-SYNC can still hold
                # deployed configuration.
                pvlan_net = getattr(self, "pvlan_request", False) and self.pvlan_kind(net)
                if network_status.upper() in ("OUT-OF-SYNC", "FAILED") and not pvlan_net:
                    self.diff_delete.update({net: "OUT-OF-SYNC"})
                    networks_to_remove.append(net)
                elif network_status.upper() == "NA" or network_status == "":
                    self.diff_delete.update({net: "NA"})
                    networks_to_remove.append(net)
                else:
                    # Network is still in DEPLOYED, PENDING, or other non-terminal state
                    self.diff_delete.update({net: "DEPLOYED"})

            # Remove networks that reached terminal state
            for net in networks_to_remove:
                pending_networks.remove(net)
                msg = f"Network {net} reached terminal state, removed from pending list"
                self.log.debug(msg)

            # If we still have pending networks, sleep before next retry
            if pending_networks:
                msg = f"Still waiting for {len(pending_networks)} network(s): {pending_networks}"
                self.log.debug(msg)
                time.sleep(self.WAIT_TIME_FOR_DELETE_LOOP)

        # Check if we timed out
        if pending_networks:
            msg = "Timeout waiting for networks to be ready for deletion. "
            msg += f"Pending networks: {pending_networks}, "
            msg += f"States: {[(net, self.diff_delete.get(net)) for net in pending_networks]}"
            self.fail_after_writes(msg)

        msg = "All networks reached terminal state. Ready for deletion."
        self.log.debug(msg)
        return True

    def wait_for_network_attachments_del_ready(self):
        """
        # Summary

        Wait for network attachments to be ready for deletion by checking lanAttachState.

        Uses batched GET_NET_ATTACH API calls to check all networks per retry iteration.
        Terminal states (ready for deletion):
        - NA: Attachment has been removed
        - OUT-OF-SYNC, FAILED: Can proceed with cleanup
        - Other states: Must wait for undeployment to complete

        ## Raises

        Calls fail_json if timeout is reached while waiting for attachments.
        """
        caller = inspect.stack()[1][3]
        msg = f"ENTERED. caller: {caller}, fabric_type: {self.fabric_type}"
        self.log.debug(msg)

        method = "GET"
        if not self.diff_delete:
            return True

        # Create list of networks pending deletion readiness
        pending_networks = list(self.diff_delete.keys())
        network_count = len(pending_networks)
        base_timeout = max(network_count * 30, 500)
        retry_count = max(base_timeout // self.WAIT_TIME_FOR_DELETE_LOOP, 1)

        msg = f"Waiting for {len(pending_networks)} network(s) attachments to reach terminal state. "
        msg += f"network_count: {network_count}, base_timeout: {base_timeout}s, retry_count: {retry_count}"
        self.log.debug(msg)

        deploy_triggered = set()  # Track networks that had deploy triggered
        batch_size = 30

        while pending_networks and retry_count > 0:
            retry_count -= 1

            networks_by_name = {}
            poll_incomplete = False

            # Keep the query string small enough for large delete batches.
            for index in range(0, len(pending_networks), batch_size):
                network_names = ",".join(pending_networks[index:index + batch_size])
                path = self.paths["GET_NET_ATTACH"].format(self.fabric, network_names)
                resp = dcnm_send(self.module, method, path)

                if not isinstance(resp, dict):
                    msg = "Unexpected response while waiting for network attachments. "
                    msg += f"path: {path}, response_type: {type(resp).__name__}, response: {str(resp)[:500]}"
                    self.fail_after_writes(msg)

                data = resp.get("DATA")
                if data is None:
                    poll_incomplete = True
                    break

                if not isinstance(data, list):
                    msg = "Unexpected DATA while waiting for network attachments. "
                    msg += f"path: {path}, return_code: {resp.get('RETURN_CODE')}, "
                    msg += f"data_type: {type(data).__name__}, data: {str(data)[:500]}"
                    self.fail_after_writes(msg)

                sanitized_data = sanitize_lan_attach_list(data) if data else []
                if not isinstance(sanitized_data, list):
                    msg = "Unexpected sanitized DATA while waiting for network attachments. "
                    msg += f"path: {path}, data_type: {type(sanitized_data).__name__}"
                    self.fail_after_writes(msg)

                for net_data in sanitized_data:
                    if not isinstance(net_data, dict):
                        msg = "Unexpected network attachment entry while waiting for network attachments. "
                        msg += f"path: {path}, entry_type: {type(net_data).__name__}, entry: {str(net_data)[:500]}"
                        self.fail_after_writes(msg)

                    network_name = net_data.get("networkName")
                    if network_name:
                        networks_by_name[network_name] = net_data

            if poll_incomplete:
                time.sleep(self.WAIT_TIME_FOR_DELETE_LOOP)
                continue

            # Process all pending networks
            networks_to_remove = []

            # Batch collection for optimization: collect all networks needing detach/deploy
            batch_detach_payload = []
            batch_deploy_payload = {}
            networks_needing_deploy = []
            pvlan_detach = []
            pvlan_deploy = set()

            for net in pending_networks:
                net_data = networks_by_name.get(net)

                if not net_data:
                    # Network not found in response, mark as ready
                    self.diff_delete.update({net: "NA"})
                    networks_to_remove.append(net)
                    continue

                if getattr(self, "pvlan_request", False) and self.pvlan_kind(net):
                    if self.pvlan_removal_settled(net, net_data.get("lanAttachList") or [], pvlan_detach, pvlan_deploy):
                        self.diff_delete.update({net: "NA"})
                        networks_to_remove.append(net)
                    else:
                        self.diff_delete.update({net: "DEPLOYED"})
                    continue

                attach_list = net_data.get("lanAttachList", [])

                # Single pass optimization: collect all needed information in one loop
                pending_attaches = []
                all_terminal = True
                has_out_of_sync = False

                for attach in attach_list:
                    state = attach.get("lanAttachState", "")

                    if state == "PENDING":
                        pending_attaches.append(attach)
                        all_terminal = False
                    elif state in ("OUT-OF-SYNC", "FAILED"):
                        has_out_of_sync = True
                    elif state != "NA":
                        all_terminal = False

                # Process pending attachments for batch operations (only if not already triggered)
                if pending_attaches and net not in deploy_triggered:
                    # Build detach payload for this network
                    payload_net = {
                        "networkName": net,
                        "lanAttachList": []
                    }

                    for attach in pending_attaches:
                        payload_atch = {
                            "serialNumber": attach.get("switchSerialNo"),
                            "networkName": net,
                            "fabric": self.fabric,
                            "deployment": False
                        }
                        payload_net["lanAttachList"].append(payload_atch)

                        # Add to deploy payload - accumulate network names per serial
                        serial = attach.get("switchSerialNo")
                        if serial:
                            if serial not in batch_deploy_payload:
                                batch_deploy_payload[serial] = net
                            else:
                                # Check for exact match in comma-separated list to avoid substring issues
                                existing_networks = batch_deploy_payload[serial].split(",")
                                if net not in existing_networks:
                                    batch_deploy_payload[serial] += "," + net

                    batch_detach_payload.append(payload_net)
                    networks_needing_deploy.append(net)
                    deploy_triggered.add(net)

                # Update network state based on terminal status
                if all_terminal:
                    final_state = "OUT-OF-SYNC" if has_out_of_sync else "NA"
                    self.diff_delete.update({net: final_state})
                    networks_to_remove.append(net)
                else:
                    self.diff_delete.update({net: "DEPLOYED"})

            self.pvlan_settle_removals(pvlan_detach, pvlan_deploy)

            # Execute batched detach operation once for all networks
            if batch_detach_payload:
                msg = f"Batch detaching {len(batch_detach_payload)} network(s) with PENDING attachments"
                self.log.debug(msg)

                # Update fabric names for multisite/multicluster
                self.update_ms_fabric(batch_detach_payload)

                path = self.paths["GET_NET"].format(self.fabric) + "/attachments"
                resp = dcnm_send(self.module, "POST", path, json.dumps(batch_detach_payload))

                if resp:
                    self.result["response"].append(resp)
                    fail, dummy_changed = self.handle_response(resp, "attach")
                    if fail:
                        msg = f"Batch detach failed for networks: {networks_needing_deploy}"
                        self.log.debug(msg)

            # Execute batched deploy operation once for all networks
            if batch_deploy_payload:
                msg = f"Batch deploying (undeploy) {len(batch_deploy_payload)} attachment(s)"
                self.log.debug(msg)

                if self.deploy_mode == "switch" and self.fabric_type != "multicluster_parent":
                    # Use switch-level deploy (undeploy operation for delete)
                    self.deploy_network_switches(
                        network_names=networks_needing_deploy,
                        is_rollback=False,
                        is_undeploy=True
                    )
                elif self.dcnm_version >= 12:
                    # Version 12+: use resource-level deploy with SN:networkNames payload
                    path = self.paths["GET_NET"].format(self.fabric)
                    deploy_path = path.replace(f"/fabrics/{self.fabric}/networks", "/networks/deploy")
                    resp = dcnm_send(self.module, "POST", deploy_path, json.dumps(batch_deploy_payload))
                    if resp:
                        self.result["response"].append(resp)
                        fail, dummy_changed = self.handle_response(resp, "deploy")
                        if fail:
                            msg = f"Batch deploy failed for networks: {networks_needing_deploy}"
                            self.log.debug(msg)
                else:
                    # Version < 12: use legacy /deployments path
                    path = self.paths["GET_NET_SWITCH_DEPLOY"].format(self.fabric)
                    resp = dcnm_send(self.module, "POST", path, json.dumps(batch_deploy_payload))
                    if resp:
                        self.result["response"].append(resp)
                        fail, dummy_changed = self.handle_response(resp, "deploy")
                        if fail:
                            msg = f"Batch deploy failed for networks: {networks_needing_deploy}"
                            self.log.debug(msg)

            # Remove networks that reached terminal state
            for net in networks_to_remove:
                pending_networks.remove(net)

            # Sleep before next retry if there are still pending networks
            if pending_networks:
                msg = f"Still waiting for {len(pending_networks)} network(s): {pending_networks}"
                self.log.debug(msg)
                time.sleep(self.WAIT_TIME_FOR_DELETE_LOOP)

        # Check if we timed out
        if pending_networks:
            msg = f"Timeout waiting for network attachments. Pending: {pending_networks}"
            self.log.debug(msg)
            for net in pending_networks:
                self.diff_delete.update({net: "TIMEOUT"})
            return False

        msg = "All network attachments reached terminal state"
        self.log.debug(msg)
        return True

    def update_ms_fabric(self, diff):
        # Update fabric field for both multisite (MFD) and multicluster parent fabrics
        if not self.is_ms_fabric and self.fabric_type != "multicluster_parent":
            return

        for list_elem in diff:
            for node in list_elem["lanAttachList"]:
                old_fabric = node.get("fabric")
                sn = node["serialNumber"]
                new_fabric = self.sn_fab.get(sn, old_fabric)
                node["fabric"] = new_fabric

    def bulk_delete_networks_with_retry(self, networks_to_delete, path, method, is_rollback=False):
        """
        # Summary

        Perform bulk delete with retry logic for controller sync issues.

        ## Description

        The controller sometimes returns a 500 error with message
        "Please do a Fabric Re-sync and try Again" for certain networks.
        This method retries the bulk delete operation up to 3 times
        with 30-second delays, retrying only the failed networks.

        ## Parameters

        - networks_to_delete: List of network names to delete
        - path: Base API path for network operations
        - method: HTTP method ("DELETE")
        - is_rollback: Whether this is a rollback operation

        ## Raises

        Calls failure() if deletion fails after all retry attempts
        """
        caller = inspect.stack()[1][3]
        method_name = inspect.stack()[0][3]

        msg = "ENTERED. "
        msg += f"caller: {caller}. "
        msg += f"networks_to_delete: {networks_to_delete}"
        self.log.debug(msg)

        max_retries = 3
        retry_delay = 30  # seconds
        max_batch_size = 30
        all_successful_networks = []
        networks_to_retry = networks_to_delete.copy()

        for attempt in range(1, max_retries + 1):
            if not networks_to_retry:
                # All networks deleted successfully
                msg = "All networks deleted successfully."
                self.log.debug(msg)
                return

            msg = f"Bulk delete attempt {attempt}/{max_retries} "
            msg += f"for {len(networks_to_retry)} networks"
            self.log.debug(msg)

            # Process in batches
            for i in range(0, len(networks_to_retry), max_batch_size):
                batch = networks_to_retry[i:i + max_batch_size]
                network_names = ','.join(batch)
                delete_path = path.replace("/networks", "") + "/bulk-delete/networks?network-names=" + network_names

                msg = f"Attempt {attempt}, batch {i // max_batch_size + 1}: "
                msg += f"method: {method}, path: {delete_path}"
                self.log.debug(msg)

                # Send the request
                response = dcnm_send(self.module, method, delete_path)

                msg = f"Attempt {attempt}, batch response: "
                msg += f"{json.dumps(response, indent=4, sort_keys=True)}"
                self.log.debug(msg)

                # Always append response for visibility
                self.result["response"].append(response)

                return_code = response.get("RETURN_CODE", 0)

                # Check if request was successful
                if return_code == 200:
                    msg = f"Attempt {attempt}: Batch delete succeeded for networks: {network_names}"
                    self.log.debug(msg)
                    # Mark as changed if not in check mode
                    if not self.module.check_mode:
                        self.result["changed"] = True
                    all_successful_networks.extend(batch)
                    continue

                # Handle partial success (500 error with failureList)
                if return_code == 500:
                    data = response.get("DATA", {})
                    success_list = data.get("successList", [])
                    failure_list = data.get("failureList", [])

                    # Track successful deletions
                    if success_list:
                        all_successful_networks.extend(success_list)
                        msg = f"Attempt {attempt}: Successfully deleted networks: "
                        msg += f"{','.join(success_list)}"
                        self.log.debug(msg)
                        if not self.module.check_mode:
                            self.result["changed"] = True

                    # Extract failed network names for retry
                    if failure_list:
                        failed_names = [item.get("name") for item in failure_list if item.get("name")]
                        failure_messages = [
                            f"{item.get('name')}: {item.get('message')}"
                            for item in failure_list
                        ]
                        msg = f"Attempt {attempt}: Failed networks: {', '.join(failure_messages)}"
                        self.log.debug(msg)

                        # If this is the last attempt, fail
                        if attempt == max_retries:
                            if is_rollback:
                                self.failed_to_rollback = True
                                return
                            msg = f"{self.class_name}.{method_name}: "
                            msg += f"Bulk delete failed after {max_retries} attempts. "
                            msg += f"Successfully deleted: {','.join(all_successful_networks) if all_successful_networks else 'None'}. "
                            msg += f"Failed: {', '.join(failure_messages)}"
                            self.log.debug(msg)
                            self.failure(response)
                            return
                    else:
                        # No failure list but 500 error - all in this batch failed
                        msg = f"Attempt {attempt}: Batch failed with 500 error, no failure details. Networks: {network_names}"
                        self.log.debug(msg)
                        if attempt == max_retries:
                            if is_rollback:
                                self.failed_to_rollback = True
                                return
                            msg = f"{self.class_name}.{method_name}: "
                            msg += f"Bulk delete failed with 500 error after {max_retries} attempts. "
                            msg += "No failure details provided by controller."
                            self.log.debug(msg)
                            self.failure(response)
                            return
                else:
                    # Other error codes
                    fail, self.result["changed"] = self.handle_response(response, "delete")
                    self.log.debug("Bulk deletion failed for networks %s with response: %s", network_names, response)
                    if fail:
                        if is_rollback:
                            self.failed_to_rollback = True
                            return
                        self.failure(response)
                        return

            # After processing all batches in this attempt, update retry list
            # Only retry networks that actually failed (not in success list)
            if attempt < max_retries:
                networks_to_retry = [net for net in networks_to_retry if net not in all_successful_networks]
                if networks_to_retry:
                    msg = f"Waiting {retry_delay} seconds before retry {attempt + 1}..."
                    self.log.debug(msg)
                    time.sleep(retry_delay)

    def push_to_remote(self, is_rollback=False):
        caller = inspect.stack()[1][3]

        msg = "ENTERED. "
        msg += f"caller: {caller}. "
        msg += f"is_rollback: {is_rollback}"
        self.log.debug(msg)

        # Populate serial number maps from calculated diffs before any push operations
        # This ensures maps contain only switches affected by current operation
        if self.fabric_type not in ["multisite_child", "multicluster_child"]:
            self.populate_sn_maps_from_diffs()

        path = self.paths["GET_NET"].format(self.fabric)

        # PVLAN networks go one at a time through the per-network endpoints so
        # the family order holds; the bulk endpoints keep handling regular networks.
        pvlan_updates = [net for net in self.diff_create_update if self.pvlan_type_of(net)]
        regular_updates = [net for net in self.diff_create_update if not self.pvlan_type_of(net)]

        method = "PUT"
        if regular_updates:
            # Get skipped attributes for parent fabrics
            skipped_attributes = self.get_skipped_attributes()
            template_mapping = self.get_template_config_mapping()

            # Convert skipped spec attributes to template config keys
            skipped_template_keys = set()
            for attr in skipped_attributes:
                if attr in template_mapping:
                    skipped_template_keys.add(template_mapping[attr])

            action = "create"
            use_bulk = self.has_bulk_api and self.fabric_type != "multicluster_parent"
            # Initialize based on API type
            if use_bulk:
                bulk_payload = []
                verb = "PUT"
                bulk_path = self.paths["UPDATE_NET_BULK"]
            else:
                verb = "PUT"
                base_path = self.paths["GET_NET"].format(self.fabric)

            # Process each network
            for net in regular_updates:
                # Parse template config
                json_to_dict = json.loads(net["networkTemplateConfig"])
                network_name = json_to_dict.get("networkName")

                msg = f"Processing network {network_name}"
                self.log.debug(msg)

                # Remove skipped attributes
                for key in list(json_to_dict.keys()):
                    if key in skipped_template_keys:
                        del json_to_dict[key]

                if use_bulk:
                    # Build network object for bulk API (dict template config)
                    network_obj = {
                        "fabric": net["fabric"],
                        "networkName": net["networkName"],
                        "displayName": net.get("displayName", net["networkName"]),
                        "networkId": net["networkId"],
                        "networkTemplate": net["networkTemplate"],
                        "networkExtensionTemplate": net["networkExtensionTemplate"],
                        "vrf": net["vrf"],
                        "networkTemplateConfig": json_to_dict  # Dict
                    }
                    bulk_payload.append(network_obj)
                else:
                    # Individual update - keep JSON string format
                    net["networkTemplateConfig"] = json.dumps(json_to_dict)
                    update_path = base_path + "/{0}".format(net["networkName"])

                    resp = dcnm_send(self.module, verb, update_path, json.dumps(net))
                    self.result["response"].append(resp)
                    fail, self.result["changed"] = self.handle_response(resp, action)
                    if fail:
                        if is_rollback:
                            self.failed_to_rollback = True
                            return
                        self.failure(resp)

            # Send bulk request if applicable
            if use_bulk and bulk_payload:
                msg = f"Sending v2 bulk-update request for {len(bulk_payload)} network(s)"
                self.log.debug(msg)

                resp = dcnm_send(self.module, verb, bulk_path, json.dumps(bulk_payload))
                self.result["response"].append(resp)
                fail, self.result["changed"] = self.handle_response(resp, action)
                if fail:
                    if is_rollback:
                        self.failed_to_rollback = True
                        return
                    self.failure(resp)

        if pvlan_updates:
            self.pvlan_push_networks(pvlan_updates, "PUT")
        #
        # The detach and un-deploy operations are executed before the create,attach and deploy to particularly
        # address cases where a VLAN of a network being deleted is re-used on a new network being created. This is
        # needed specially for state: overridden
        #

        method = "POST"
        if self.diff_detach and getattr(self, "pvlan_request", False):
            self.pvlan_push_attachments(self.diff_detach, detach_step=True)
        elif self.diff_detach:
            detach_path = path + "/attachments"

            # Update the fabric name to specific fabric which the switches are part of.
            self.update_ms_fabric(self.diff_detach)

            for d_a in self.diff_detach:
                for v_a in d_a["lanAttachList"]:
                    if v_a.get("is_deploy"):
                        del v_a["is_deploy"]
                    self.normalize_attachment_torports_for_payload(v_a)

            resp = dcnm_send(self.module, method, detach_path, json.dumps(self.diff_detach))
            self.result["response"].append(resp)
            fail, self.result["changed"] = self.handle_response(resp, "attach")
            if fail:
                if is_rollback:
                    self.failed_to_rollback = True
                    return
                self.failure(resp)

        method = "POST"
        payload = copy.deepcopy(self.diff_undeploy)
        delete_ready = False
        if self.diff_undeploy:
            if getattr(self, "pvlan_request", False) and self.fabric_type == "standalone":
                self.pvlan_deploy(self.pvlan_undeploy_keys(payload))
            elif self.deploy_mode == "switch" and self.fabric_type != "multicluster_parent":
                # Use switch-level deploy (undeploy operation)
                self.deploy_network_switches(payload, is_rollback, is_undeploy=True)
            elif self.dcnm_version >= 12:
                # Use resource-level deploy: /networks/deploy path with SN:networkNames
                path = self.paths["GET_NET"].format(self.fabric)
                deploy_path = path.replace(f"/fabrics/{self.fabric}/networks", "/networks/deploy")
                deploy_payload = self.network_serial_payload_transform(payload, is_undeploy=True)
                resp = dcnm_send(self.module, method, deploy_path, json.dumps(deploy_payload))
                if resp is not None:
                    self.result["response"].append(resp)
                    fail, self.result["changed"] = self.handle_response(resp, "deploy")
                    if fail:
                        if is_rollback:
                            self.failed_to_rollback = True
                            return
                        self.failure(resp)
            else:
                # Version < 12: use legacy /deployments path with networkNames
                path = self.paths["GET_NET"].format(self.fabric)
                deploy_path = path + "/deployments"
                deploy_payload = payload
                resp = dcnm_send(self.module, method, deploy_path, json.dumps(deploy_payload))
                if resp is not None:
                    self.result["response"].append(resp)
                    fail, self.result["changed"] = self.handle_response(resp, "deploy")
                    if fail:
                        if is_rollback:
                            self.failed_to_rollback = True
                            return
                        self.failure(resp)

            # Use the self.wait_for_network_attachments_del_ready() function to refresh the state
            # of self.diff_delete dict and re-attempt the undeploy action if
            # the state of the network is "OUT-OF-SYNC"
            delete_ready = self.wait_for_network_attachments_del_ready()
            undeploy_retry_needed = any(
                str(state).upper() == "OUT-OF-SYNC" for state in self.diff_delete.values()
            )
            if delete_ready and undeploy_retry_needed:
                msg = "Networks in OUT-OF-SYNC state detected. Retrying undeploy."
                self.log.debug(msg)

                # Reset delete_ready since we're performing another deploy operation
                delete_ready = False

                if self.deploy_mode == "switch" and self.fabric_type != "multicluster_parent":
                    # Use switch-level deploy (undeploy retry)
                    self.deploy_network_switches(payload, is_rollback, is_undeploy=True)
                elif self.dcnm_version >= 12:
                    # Use resource-level deploy: /networks/deploy path with SN:networkNames
                    path = self.paths["GET_NET"].format(self.fabric)
                    deploy_path = path.replace(f"/fabrics/{self.fabric}/networks", "/networks/deploy")
                    deploy_payload = self.network_serial_payload_transform(payload, is_undeploy=True)
                    resp = dcnm_send(self.module, method, deploy_path, json.dumps(deploy_payload))
                    if resp is not None:
                        self.result["response"].append(resp)
                        fail, self.result["changed"] = self.handle_response(resp, "deploy")
                        if fail:
                            if is_rollback:
                                self.failed_to_rollback = True
                                return
                            self.failure(resp)
                else:
                    # Version < 12: use legacy /deployments path with networkNames
                    path = self.paths["GET_NET"].format(self.fabric)
                    deploy_path = path + "/deployments"
                    deploy_payload = payload
                    resp = dcnm_send(self.module, method, deploy_path, json.dumps(deploy_payload))
                    if resp is not None:
                        self.result["response"].append(resp)
                        fail, self.result["changed"] = self.handle_response(resp, "deploy")
                        if fail:
                            if is_rollback:
                                self.failed_to_rollback = True
                                return
                            self.failure(resp)

        method = "DELETE"
        del_failure = ""

        # First, wait for attachments to be ready for deletion (lanAttachState = NA)
        attachments_ready = delete_ready or self.wait_for_network_attachments_del_ready()

        # Then, wait for network itself to be ready for deletion (networkStatus = NA/OUT-OF-SYNC/FAILED)
        if attachments_ready:
            networks_ready = self.wait_for_network_del_ready()
        else:
            networks_ready = False

        # Below, attachments that never become ready skip the deletion without
        # an error. Report it for PVLAN requests instead of a successful run.
        if self.diff_delete and not attachments_ready and not is_rollback and getattr(self, "pvlan_request", False):
            not_ready = sorted(net for net, state in self.diff_delete.items() if state == "TIMEOUT")
            self.failure(
                "Attachments of networks {0} did not reach a state ready for deletion; "
                "no network was deleted".format(",".join(not_ready))
            )

        if self.diff_delete and networks_ready:
            resp = ""
            networks_to_delete = []
            supports_bulk_delete = self.fabric_type in [
                "standalone",
                "multisite_parent",
                "multicluster_parent",
            ]

            pvlan_deletes = []

            # Separate networks by state
            for net, state in self.diff_delete.items():
                if state == "TIMEOUT":
                    del_failure += net + ","
                    resp = "Timeout waiting for network to be in delete ready state.\n"
                    continue

                if self.pvlan_kind(net):
                    pvlan_deletes.append(net)
                elif supports_bulk_delete:
                    networks_to_delete.append(net)
                else:
                    # Fall back to individual deletes for fabric types without bulk-delete support.
                    delete_path = path + "/" + net
                    delete_payload = {net: "NA"}
                    resp = dcnm_send(self.module, method, delete_path, json.dumps(delete_payload))
                    self.result["response"].append(resp)
                    fail, self.result["changed"] = self.handle_response(resp, "delete")
                    if fail:
                        if is_rollback:
                            self.failed_to_rollback = True
                            return
                        self.failure(resp)

            # Use the bulk-delete API with retry logic for standalone, MSD parent, and multicluster parent fabrics.
            if supports_bulk_delete and networks_to_delete:
                self.bulk_delete_networks_with_retry(
                    networks_to_delete,
                    path,
                    method,
                    is_rollback
                )

            if pvlan_deletes:
                self.pvlan_delete_networks(pvlan_deletes)

        if del_failure:
            fail_msg = "Deletion of Networks {0} has failed: {1}".format(del_failure[:-1], resp)
            self.result["response"].append(resp)
            if is_rollback:
                self.failed_to_rollback = True
                return
            self.failure(fail_msg)

        pvlan_creates = [net for net in self.diff_create if self.pvlan_type_of(net)]
        regular_creates = [net for net in self.diff_create if not self.pvlan_type_of(net)]

        if regular_creates:
            # Get skipped attributes for parent fabrics
            skipped_attributes = self.get_skipped_attributes()
            template_mapping = self.get_template_config_mapping()

            # Convert skipped spec attributes to template config keys
            skipped_template_keys = set()
            for attr in skipped_attributes:
                if attr in template_mapping:
                    skipped_template_keys.add(template_mapping[attr])

            payload_list = []

            for net in regular_creates:
                json_to_dict = json.loads(net["networkTemplateConfig"])
                vlanId = json_to_dict.get("vlanId", "")

                if not vlanId:
                    vlan_path = self.paths["GET_VLAN"].format(self.fabric)
                    vlan_data = dcnm_send(self.module, "GET", vlan_path)

                    if vlan_data["RETURN_CODE"] != 200:
                        self.fail_after_writes("Failure getting autogenerated vlan_id {0}".format(vlan_data))
                    vlanId = vlan_data["DATA"]

                t_conf = self.build_create_template_config(json_to_dict, vlanId, skipped_template_keys)

                net.update({"networkTemplateConfig": json.dumps(t_conf)})

                # Send individual creates for multicluster_parent or version < 12.2
                if self.fabric_type == "multicluster_parent" or self.dcnm_version < 12.2:
                    method = "POST"
                    resp = dcnm_send(self.module, method, path, json.dumps(net))
                    self.result["response"].append(resp)
                    fail, self.result["changed"] = self.handle_response(resp, "create")
                    if fail:
                        if is_rollback:
                            self.failed_to_rollback = True
                            return
                        self.failure(resp)
                else:
                    # Collect for bulk create
                    payload_list.append(net)

            # Send bulk create for non-multicluster_parent fabrics with version >= 12.2
            if self.fabric_type != "multicluster_parent" and self.dcnm_version >= 12.2 and payload_list:
                method = "POST"
                create_path = self.paths["GET_NET_BULK"]
                resp = dcnm_send(self.module, method, create_path, json.dumps(payload_list))
                self.result["response"].append(resp)
                fail, self.result["changed"] = self.handle_response(resp, "create")
                if fail:
                    if is_rollback:
                        self.failed_to_rollback = True
                        return
                    self.failure(resp)

        if pvlan_creates:
            self.pvlan_push_networks(pvlan_creates, "POST")

        method = "POST"
        if self.diff_attach and getattr(self, "pvlan_request", False):
            self.pvlan_push_attachments(self.diff_attach, detach_step=False)
        elif self.diff_attach:
            attach_path = path + "/attachments"

            # Update the fabric name to specific fabric which the switches are part of.
            self.update_ms_fabric(self.diff_attach)

            for d_a in self.diff_attach:
                for v_a in d_a["lanAttachList"]:
                    if v_a.get("is_deploy"):
                        del v_a["is_deploy"]
                    v_a.pop("_svi_supplied", None)
                    self.normalize_attachment_torports_for_payload(v_a)

            # Calculate dynamic retry count based on number of attachments
            attachment_count = sum(len(net.get("lanAttachList", [])) for net in self.diff_attach)
            base_timeout = max(attachment_count * 30, 500)  # 30 seconds per attachment, minimum 500s
            retry_count = max(base_timeout // 1, 1)  # 1 second sleep per retry

            msg = f"Attempting to attach {attachment_count} network attachment(s). "
            msg += f"attachment_count: {attachment_count}, base_timeout: {base_timeout}s, retry_count: {retry_count}"
            self.log.debug(msg)

            for attempt in range(0, retry_count):
                resp = dcnm_send(self.module, method, attach_path, json.dumps(self.diff_attach))
                update_in_progress = False
                data = resp.get("DATA", {})
                if isinstance(data, dict):
                    response_values = data.values()
                elif isinstance(data, list):
                    response_values = data
                elif data is None:
                    response_values = []
                else:
                    response_values = [data]
                for value in response_values:
                    if re.search(r"Failed.*Please try after some time", str(value)):
                        update_in_progress = True
                if update_in_progress:
                    time.sleep(1)
                    continue

                break
            self.result["response"].append(resp)
            fail, self.result["changed"] = self.handle_response(resp, "attach")
            # If we get here and an update_in_progress is True then
            # not all of the attachments were successful which represents a
            # failure condition.
            if fail or update_in_progress:
                if is_rollback:
                    self.failed_to_rollback = True
                    return
                self.failure(resp)

        method = "POST"
        if getattr(self, "pvlan_request", False) and self.fabric_type == "standalone":
            # The saved removals of the run go with the deploy of the diff, and
            # only the attach map of each deployed network is taken.
            keys = {(name, serial) for name, serials in self.pvlan_removals.items() for serial in serials}
            for name in (self.diff_deploy or {}).get("networkNames", "").split(","):
                keys |= {(name.strip(), serial) for serial in self.network_sn_attach_map.get(name.strip(), set())}
            self.pvlan_deploy(keys)
            return

        if self.diff_deploy:
            # For multicluster_parent and multisite_parent, prepare payload for action plugin
            if self.fabric_type == "multicluster_parent" or self.fabric_type == "multisite_parent":
                if self.fabric_type == "multicluster_parent":
                    # NDFC accepts multicluster parent network deploys through
                    # the top-down resource endpoint, not switch config-deploy.
                    diff_deploy = self.network_serial_payload_transform_for_deploy(self.diff_deploy)
                    self.deploy_payload = {"payload": diff_deploy, "deploy_mode": "resource"}
                    return

                # Transform multisite parent payload based on deploy_mode
                if self.deploy_mode == "switch":
                    # Use centralized method to get switch serials (normal deploy)
                    diff_deploy = self.get_deploy_switch_serials(self.diff_deploy, is_undeploy=False)
                else:
                    # Use resource mode: transform to serial->networks mapping
                    diff_deploy = self.network_serial_payload_transform(self.diff_deploy, is_undeploy=False)

                # Wrap in structured format for type checking in action plugin
                self.deploy_payload = {"payload": diff_deploy}
                return

            # For standalone/child fabrics, deploy directly with version-dependent paths
            if self.dcnm_version >= 12:
                # Version 12+: Determine deploy path and payload format based on deploy_mode
                if self.deploy_mode == "switch":
                    # Use switch-level deploy (normal deploy operation)
                    self.deploy_network_switches(self.diff_deploy, is_rollback, is_undeploy=False)
                    return
                else:
                    # Use resource-level deploy: /networks/deploy path with networkNames
                    path = self.paths["GET_NET"].format(self.fabric)
                    deploy_path = path.replace(f"/fabrics/{self.fabric}/networks", "/networks/deploy")
                    deploy_payload = self.network_serial_payload_transform(self.diff_deploy, is_undeploy=False)
            else:
                # Version < 12: use legacy /deployments path with networkNames
                path = self.paths["GET_NET"].format(self.fabric)
                deploy_path = path + "/deployments"
                deploy_payload = self.diff_deploy

            resp = dcnm_send(self.module, method, deploy_path, json.dumps(deploy_payload))
            self.result["response"].append(resp)
            fail, self.result["changed"] = self.handle_response(resp, "deploy")
            if fail:
                if is_rollback:
                    self.failed_to_rollback = True
                    return
                self.failure(resp)

    def build_create_template_config(self, json_to_dict, vlanId, skipped_template_keys):
        """Return the template config sent when a network is created with an explicit networkId."""
        t_conf = {
            "vlanId": vlanId,
            "gatewayIpAddress": json_to_dict.get("gatewayIpAddress", ""),
            "isLayer2Only": json_to_dict.get("isLayer2Only", False),
            "tag": json_to_dict.get("tag", ""),
            "vlanName": json_to_dict.get("vlanName", ""),
            "intfDescription": json_to_dict.get("intfDescription", ""),
            "mtu": json_to_dict.get("mtu", ""),
            "suppressArp": json_to_dict.get("suppressArp", False),
            "dhcpServers": json_to_dict.get("dhcpServers", ""),
            "loopbackId": json_to_dict.get("loopbackId", ""),
            "mcastGroup": json_to_dict.get("mcastGroup", ""),
            "gatewayIpV6Address": json_to_dict.get("gatewayIpV6Address", ""),
            "secondaryGW1": json_to_dict.get("secondaryGW1", ""),
            "secondaryGW2": json_to_dict.get("secondaryGW2", ""),
            "secondaryGW3": json_to_dict.get("secondaryGW3", ""),
            "secondaryGW4": json_to_dict.get("secondaryGW4", ""),
            "trmEnabled": json_to_dict.get("trmEnabled", False),
            "rtBothAuto": json_to_dict.get("rtBothAuto", False),
            "enableL3OnBorder": json_to_dict.get("enableL3OnBorder", False),
            "networkName": json_to_dict.get("networkName", False),
        }

        if self.dcnm_version > 11:
            t_conf.update(ENABLE_NETFLOW=json_to_dict.get("ENABLE_NETFLOW", False))
            t_conf.update(SVI_NETFLOW_MONITOR=json_to_dict.get("SVI_NETFLOW_MONITOR", ""))
            t_conf.update(VLAN_NETFLOW_MONITOR=json_to_dict.get("VLAN_NETFLOW_MONITOR", ""))
        if "xconnect" in json_to_dict:
            t_conf.update(xconnect=json_to_dict["xconnect"])
        if self._has_ipv4_acl_in(json_to_dict):
            t_conf[self.IPV4_ACL_IN_TEMPLATE_KEY] = self._get_ipv4_acl_in(
                json_to_dict
            )

        if self.fabric_type not in ["multisite_child", "multicluster_child"]:
            self.apply_secondary_gws_compat(t_conf)

        # Remove skipped attributes from template config for parent fabrics
        for key in list(t_conf.keys()):
            if key in skipped_template_keys:
                del t_conf[key]

        return t_conf

    def get_fabric_multicast_group_address(self) -> str:
        """
        # Summary

        -   If fabric REPLICATION_MODE is "Ingress", default multicast group
            address should be set to ""
        -   If fabric REPLICATION_MODE is "Multicast", default multicast group
            address is set to 239.1.1.0 for ND version 11, and 239.1.1.1 for
            NDFC version 12

        ## Raises

        Call fail_json for any unhandled combinations of REPLICATION_MODE and
        version.
        """
        controller_version: int = 12
        if self.dcnm_version is not None:
            controller_version = self.dcnm_version

        fabric_multicast_group_address: str = ""
        replication_mode: str = self.fabric_det.get("nvPairs", {}).get("REPLICATION_MODE", "Ingress")
        if replication_mode.lower() == "ingress":
            fabric_multicast_group_address = ""
        elif replication_mode.lower() == "multicast" and controller_version == 11:
            fabric_multicast_group_address = "239.1.1.0"
        elif replication_mode.lower() == "multicast" and controller_version > 11:
            fabric_multicast_group_address = "239.1.1.1"
        else:
            msg = "Unhandled REPLICATION_MODE or controller version. "
            msg += f"REPLICATION_MODE {replication_mode}, "
            msg += f"controller version {self.dcnm_version}."
            self.module.fail_json(msg=msg)
        return fabric_multicast_group_address

    def get_skipped_attributes(self):
        """
        Get list of attributes that should be skipped for parent fabrics.

        For parent fabrics, returns all child spec attributes except net_name and deploy.
        For child and standalone fabrics, returns empty list.

        Returns:
            list: List of attribute names to skip
        """
        if "_parent" != self.fabric_type:
            return []

        # Get child spec dynamically using parameter
        child_net_spec = self.get_network_spec(fabric_type="multisite_child")

        # Extract all attribute names except net_name and deploy
        skipped_attrs = [attr for attr in child_net_spec.keys()
                         if attr not in ["net_name", "deploy", "vlan_id", "vrf_name", "is_l2only"]]

        return skipped_attrs

    def _ndfc_version_gte(self, target):
        """Check if NDFC version >= target. Uses tuple comparison on version segments."""
        if not getattr(self, 'ndfc_version', None):
            return False
        try:
            current = tuple(int(x) for x in self.ndfc_version.split(".")[:3])
            required = tuple(int(x) for x in target.split(".")[:3])
            return current >= required
        except (ValueError, AttributeError):
            return False

    def _supports_ipv4_acl_in_version(self):
        """Return whether patch_version enables the SVI ACL field."""
        patch_version = getattr(self, "patch_version", None)
        if patch_version == self.IPV4_ACL_IN_PATCH_VERSION:
            return True
        if not isinstance(patch_version, str):
            return False

        version_parts = patch_version.split(".")
        if len(version_parts) < 3 or any(
            not part.isdigit() for part in version_parts
        ):
            return False
        current_version = tuple(int(part) for part in version_parts[:3])
        return current_version >= self.IPV4_ACL_IN_MIN_ND_VERSION

    def _supports_ipv4_acl_in(self):
        """Return whether this invocation may manage the SVI ACL field."""
        return (
            self._supports_ipv4_acl_in_version()
            and getattr(self, "fabric_type", None) in [
                "standalone",
                "multisite_parent",
                "multicluster_parent",
            ]
        )

    def _has_ipv4_acl_in(self, template_config):
        """Return whether a controller template contains the SVI ACL field."""
        return (
            self.IPV4_ACL_IN_TEMPLATE_KEY in template_config
            or self.IPV4_ACL_IN_LEGACY_TEMPLATE_KEY in template_config
        )

    def _get_ipv4_acl_in(self, template_config):
        """Return the controller SVI ACL value, preferring its canonical key."""
        if self.IPV4_ACL_IN_TEMPLATE_KEY in template_config:
            return template_config.get(self.IPV4_ACL_IN_TEMPLATE_KEY) or ""
        return template_config.get(self.IPV4_ACL_IN_LEGACY_TEMPLATE_KEY) or ""

    def get_template_config_mapping(self):
        """
        Get mapping from network spec attributes to template config keys.

        Returns:
            dict: Mapping from spec attribute to template config key
        """
        mapping = {
            "vlan_id": "vlanId",
            "gw_ip_subnet": "gatewayIpAddress",
            "is_l2only": "isLayer2Only",
            "routing_tag": "tag",
            "vlan_name": "vlanName",
            "int_desc": "intfDescription",
            "mtu_l3intf": "mtu",
            "arp_suppress": "suppressArp",
            "dhcp_srvr1_ip": "dhcpServerAddr1",
            "dhcp_srvr2_ip": "dhcpServerAddr2",
            "dhcp_srvr3_ip": "dhcpServerAddr3",
            "dhcp_srvr1_vrf": "vrfDhcp",
            "dhcp_srvr2_vrf": "vrfDhcp2",
            "dhcp_srvr3_vrf": "vrfDhcp3",
            "dhcp_servers": "dhcpServers",
            "dhcp_loopback_id": "loopbackId",
            "multicast_group_address": "mcastGroup",
            "gw_ipv6_subnet": "gatewayIpV6Address",
            "secondary_ip_gw1": "secondaryGW1",
            "secondary_ip_gw2": "secondaryGW2",
            "secondary_ip_gw3": "secondaryGW3",
            "secondary_ip_gw4": "secondaryGW4",
            "trm_enable": "trmEnabled",
            "route_target_both": "rtBothAuto",
            "l3gw_on_border": "enableL3OnBorder",
            "netflow_enable": "ENABLE_NETFLOW",
            "intfvlan_nf_monitor": "SVI_NETFLOW_MONITOR",
            "vlan_nf_monitor": "VLAN_NETFLOW_MONITOR"
        }
        if self._ndfc_version_gte("12.4.1"):
            mapping["xconnect"] = "xconnect"
        if self._supports_ipv4_acl_in():
            mapping["ipv4_acl_in"] = self.IPV4_ACL_IN_TEMPLATE_KEY
        return mapping

    def get_network_spec(self, fabric_type=None):
        """
        Get network specification based on fabric type and state.

        Args:
            fabric_type (str, optional): Override fabric type. If None, uses self.fabric_type.

        Returns:
            dict: Network specification dictionary
        """
        mcast_group_addr = self.get_fabric_multicast_group_address()
        is_query_state = self.params["state"] == "query"

        # Use parameter if provided, otherwise use instance fabric_type
        net_fabric_type = fabric_type if fabric_type is not None else self.fabric_type

        # Define the restricted spec for MSD child configurations
        if "_child" in net_fabric_type:
            net_spec = dict(
                net_name=dict(required=True, type="str", length_max=64),
                vrf_name=dict(type="str", length_max=32),
                dhcp_loopback_id=dict(type="int", range_min=0, range_max=1023),
                netflow_enable=dict(type="bool", default=False),
                vlan_nf_monitor=dict(type="str"),
                trm_enable=dict(type="bool", default=False),
                multicast_group_address=dict(type="ipv4", default=mcast_group_addr),
                l3gw_on_border=dict(type="bool", default=False),
                dhcp_srvr1_ip=dict(type="ipv4", default=""),
                dhcp_srvr2_ip=dict(type="ipv4", default=""),
                dhcp_srvr3_ip=dict(type="ipv4", default=""),
                dhcp_srvr1_vrf=dict(type="str", length_max=32),
                dhcp_srvr2_vrf=dict(type="str", length_max=32),
                dhcp_srvr3_vrf=dict(type="str", length_max=32),
                dhcp_servers=dict(type="list", elements="dict", default=[]),
                deploy=dict(type="bool", default=True if not is_query_state else None),
                is_l2only=dict(type="bool", default=False),
            )
        elif "_parent" in net_fabric_type:
            # Parent-specific attributes: attributes present in full spec but not in child spec
            net_spec = dict(
                net_name=dict(required=True, type="str", length_max=64),
                display_name=dict(type="str"),
                net_id=dict(type="int", range_max=16777214),
                vrf_name=dict(type="str", length_max=32),
                attach=dict(type="list"),
                deploy=dict(type="bool", default=True if not is_query_state else None),
                gw_ip_subnet=dict(type="ipv4_subnet", default=""),
                vlan_id=dict(type="int", range_max=4094),
                routing_tag=dict(type="int", default=12345, range_max=4294967295),
                net_template=dict(type="str", default="Default_Network_Universal"),
                net_extension_template=dict(type="str", default="Default_Network_Extension_Universal"),
                is_l2only=dict(type="bool", default=False),
                vlan_name=dict(type="str", length_max=128),
                int_desc=dict(type="str", length_max=258),
                mtu_l3intf=dict(type="int", range_min=68, range_max=9216),
                arp_suppress=dict(type="bool", default=False),
                gw_ipv6_subnet=dict(type="ipv6_subnet", default=""),
                secondary_ip_gw1=dict(type="ipv4", default=""),
                secondary_ip_gw2=dict(type="ipv4", default=""),
                secondary_ip_gw3=dict(type="ipv4", default=""),
                secondary_ip_gw4=dict(type="ipv4", default=""),
                route_target_both=dict(type="bool", default=False),
                intfvlan_nf_monitor=dict(type="str"),
                ipv4_acl_in=dict(type="str", length_min=1, length_max=64),
            )

            # Adjust deploy field for query state
            if is_query_state:
                net_spec["deploy"] = dict(type="bool")
        else:
            # Full specification for non-child, non-parent fabrics
            net_spec = dict(
                net_name=dict(required=True, type="str", length_max=64),
                display_name=dict(type="str"),
                net_id=dict(type="int", range_max=16777214),
                vrf_name=dict(type="str", length_max=32),
                attach=dict(type="list"),
                deploy=dict(type="bool", default=True if not is_query_state else None),
                gw_ip_subnet=dict(type="ipv4_subnet", default=""),
                vlan_id=dict(type="int", range_max=4094),
                routing_tag=dict(type="int", default=12345, range_max=4294967295),
                net_template=dict(type="str", default="Default_Network_Universal"),
                net_extension_template=dict(type="str", default="Default_Network_Extension_Universal"),
                is_l2only=dict(type="bool", default=False),
                vlan_name=dict(type="str", length_max=128),
                int_desc=dict(type="str", length_max=258),
                mtu_l3intf=dict(type="int", range_min=68, range_max=9216),
                arp_suppress=dict(type="bool", default=False),
                dhcp_srvr1_ip=dict(type="ipv4", default=""),
                dhcp_srvr2_ip=dict(type="ipv4", default=""),
                dhcp_srvr3_ip=dict(type="ipv4", default=""),
                dhcp_srvr1_vrf=dict(type="str", length_max=32),
                dhcp_srvr2_vrf=dict(type="str", length_max=32),
                dhcp_srvr3_vrf=dict(type="str", length_max=32),
                dhcp_servers=dict(type="list", elements="dict", default=[]),
                dhcp_loopback_id=dict(type="int", range_min=0, range_max=1023),
                multicast_group_address=dict(type="ipv4", default=mcast_group_addr),
                gw_ipv6_subnet=dict(type="ipv6_subnet", default=""),
                secondary_ip_gw1=dict(type="ipv4", default=""),
                secondary_ip_gw2=dict(type="ipv4", default=""),
                secondary_ip_gw3=dict(type="ipv4", default=""),
                secondary_ip_gw4=dict(type="ipv4", default=""),
                trm_enable=dict(type="bool", default=False),
                route_target_both=dict(type="bool", default=False),
                l3gw_on_border=dict(type="bool", default=False),
                netflow_enable=dict(type="bool", default=False),
                intfvlan_nf_monitor=dict(type="str"),
                vlan_nf_monitor=dict(type="str"),
                ipv4_acl_in=dict(type="str", length_min=1, length_max=64),
                pvlan_type=dict(type="str", choices=["primary", "isolated", "community"]),
                pvlan_primary=dict(type="str", length_max=64),
            )
            net_spec["xconnect"] = dict(type="bool")
            # Adjust deploy field for query state
            if is_query_state:
                net_spec["deploy"] = dict(type="bool")

        return net_spec

    def validate_input(self):
        caller = inspect.stack()[1][3]

        msg = "ENTERED. "
        msg += f"caller: {caller}. "
        self.log.debug(msg)

        """Parse the playbook values, validate to param specs."""

        if self.config and self.fabric_type != "standalone":
            for net in self.config:
                if any(net.get(key) is not None for key in self.PVLAN_INPUT_KEYS):
                    self.module.fail_json(
                        msg=(
                            f"Network '{net.get('net_name', 'unknown')}': pvlan_type and pvlan_primary are "
                            f"supported only on standalone fabrics (fabric type: {self.fabric_type})."
                        )
                    )

        # Keep this check ahead of want/diff construction so an unsupported
        # request cannot reach a controller mutation path.
        if self.config:
            for net in self.config:
                if "ipv4_acl_in" not in net:
                    continue
                network_name = net.get("net_name", "unknown")
                if self.fabric_type in ["multisite_child", "multicluster_child"]:
                    self.module.fail_json(
                        msg=(
                            f"Network '{network_name}': ipv4_acl_in cannot be configured at the child fabric level; "
                            "configure it on the parent network."
                        )
                    )
                if not self._supports_ipv4_acl_in_version():
                    supplied_patch = self.patch_version if self.patch_version is not None else "not provided"
                    min_version = ".".join(str(part) for part in self.IPV4_ACL_IN_MIN_ND_VERSION)
                    self.module.fail_json(
                        msg=(
                            f"Network '{network_name}': ipv4_acl_in requires patch_version "
                            f"'{self.IPV4_ACL_IN_PATCH_VERSION}' or ND version '{min_version}' or later "
                            f"(received: {supplied_patch})."
                        )
                    )

        # Make sure mutually exclusive dhcp properties are not set
        if self.config:
            for net in self.config:
                if net.get("dhcp_servers"):
                    conflicting_keys = []
                    dhcp_individual_keys = [
                        "dhcp_srvr1_ip", "dhcp_srvr1_vrf",
                        "dhcp_srvr2_ip", "dhcp_srvr2_vrf",
                        "dhcp_srvr3_ip", "dhcp_srvr3_vrf"
                    ]

                    for key in dhcp_individual_keys:
                        if net.get(key) is not None:
                            conflicting_keys.append(key)

                    if conflicting_keys:
                        msg = "Network '{0}': dhcp_servers cannot be used together with individual DHCP server properties: {1}".format(
                            net.get("net_name", "unknown"), ", ".join(conflicting_keys)
                        )
                        self.module.fail_json(msg=msg)

        state = self.params["state"]

        # Check for invalid state combinations with MSD child
        if self.fabric_type in ["multisite_child", "multicluster_child"]:
            if state in ["overridden", "deleted"]:
                self.module.fail_json(
                    msg=f"State '{state}' is not allowed for MSD child networks. Networks cannot be "
                    "deleted or overridden in MSD child fabrics."
                )

        if state == "query":

            net_spec = self.get_network_spec()
            att_spec = dict(
                ip_address=dict(required=True, type="str"),
                ports=dict(type="list", default=[]),
                deploy=dict(type="bool", default=True),
                vlan_id=dict(type="int", range_max=4094, required=False),
                freeform_config=dict(type="str", required=False),
                svi_enabled=dict(type="bool"),
            )

            if self.config:
                msg = None
                # Validate net params
                valid_net, invalid_params = validate_list_of_dicts(self.config, net_spec, check_extra_params=self.check_extra_params)
                for net in valid_net:
                    # Check for attachment attributes in MSD child fabrics
                    if self.fabric_type in ["multisite_child", "multicluster_child"] and net.get("attach"):
                        self.module.fail_json(
                            msg=f"Network '{net.get('net_name', 'unknown')}': Attachment attributes are "
                            "not allowed for MSD child networks. MSD child fabrics do not support "
                            "network attachments."
                        )

                    if net.get("attach"):
                        valid_att, invalid_att = validate_list_of_dicts(net["attach"], att_spec, check_extra_params=self.check_extra_params)
                        net["attach"] = valid_att
                        invalid_params.extend(invalid_att)

                    if net.get("is_l2only", False) is True:
                        if net.get("vrf_name", "") is None or net.get("vrf_name", "") == "":
                            net["vrf_name"] = "NA"

                    if net.get("xconnect") is not None:
                        if net.get("xconnect", False) is True and net.get("is_l2only", False) is not True:
                            invalid_params.append(
                                f"Network '{net.get('net_name', 'unknown')}': "
                                "xconnect requires is_l2only=true"
                            )
                        if self.ndfc_version is None:
                            invalid_params.append(
                                f"Network '{net.get('net_name', 'unknown')}': "
                                "cannot validate xconnect — NDFC version lookup failed"
                            )
                        elif not self._ndfc_version_gte("12.4.1"):
                            invalid_params.append(
                                f"Network '{net.get('net_name', 'unknown')}': "
                                f"xconnect requires NDFC >= 12.4.1 (current: {self.ndfc_version})"
                            )

                    self.validated.append(net)

                if invalid_params:
                    msg = "Invalid parameters in playbook: {0}".format("\n".join(invalid_params))
                    self.module.fail_json(msg=msg)

        else:

            net_spec = self.get_network_spec()
            att_spec = dict(
                ip_address=dict(required=True, type="str"),
                ports=dict(type="list", default=[]),
                deploy=dict(type="bool", default=True),
                tor_ports=dict(required=False, type="list", elements="dict"),
                vlan_id=dict(type="int", range_max=4094, required=False),
                freeform_config=dict(type="str", required=False),
                svi_enabled=dict(type="bool"),
            )
            tor_att_spec = dict(
                ip_address=dict(required=True, type="str"),
                ports=dict(required=False, type="list", default=[]),
            )

            if self.config:
                msg = None
                # Validate net params
                valid_net, invalid_params = validate_list_of_dicts(self.config, net_spec, check_extra_params=self.check_extra_params)
                for raw_net, net in zip(self.config, valid_net):
                    # Check for attachment attributes in MSD child fabrics
                    if self.fabric_type in ["multisite_child", "multicluster_child"] and net.get("attach"):
                        self.module.fail_json(
                            msg=f"Network '{net.get('net_name', 'unknown')}': Attachment attributes are "
                            "not allowed for MSD child networks. MSD child fabrics do not support "
                            "network attachments."
                        )

                    if state != "deleted" and net.get("pvlan_type") in ("isolated", "community"):
                        # Secondary networks are Layer 2 only. get_have() reads the
                        # raw config to decide whether a VRF lookup is needed.
                        if raw_net.get("is_l2only") is None:
                            raw_net["is_l2only"] = True
                            net["is_l2only"] = True
                        elif net.get("is_l2only") is not True:
                            invalid_params.append(
                                f"Network '{net.get('net_name', 'unknown')}': {net['pvlan_type']} networks are "
                                "Layer 2 only; is_l2only must be true"
                            )
                            net["is_l2only"] = True

                    if net.get("attach"):
                        valid_att, invalid_att = validate_list_of_dicts(net["attach"], att_spec, check_extra_params=self.check_extra_params)
                        net["attach"] = valid_att
                        for attach in net["attach"]:
                            attach["deploy"] = net["deploy"]
                            if attach.get("ports"):
                                attach["ports"] = [port.capitalize() for port in attach["ports"]]
                            if attach.get("tor_ports"):
                                if self.dcnm_version == 11:
                                    msg = "Invalid parameters in playbook: tor_ports configurations are supported only on NDFC"
                                    self.module.fail_json(msg=msg)

                                valid_tor_att, invalid_tor_att = validate_list_of_dicts(attach["tor_ports"], tor_att_spec,
                                                                                        check_extra_params=self.check_extra_params)
                                attach["tor_ports"] = valid_tor_att
                                for tor in attach["tor_ports"]:
                                    if tor.get("ports"):
                                        tor["ports"] = [port.capitalize() for port in tor["ports"]]
                                invalid_params.extend(invalid_tor_att)
                        invalid_params.extend(invalid_att)

                    if state != "deleted":
                        if net.get("is_l2only", False) is True:
                            if net.get("vrf_name", "") is not None and net.get("vrf_name", "") != "":
                                invalid_params.append("vrf_name should not be specified for L2 Networks")
                            else:
                                net["vrf_name"] = "NA"
                        else:
                            if net.get("vrf_name", "") is None:
                                invalid_params.append("vrf_name is required for L3 Networks")

                        if net.get("xconnect") is not None:
                            if net.get("xconnect", False) is True and net.get("is_l2only", False) is not True:
                                invalid_params.append(
                                    f"Network '{net.get('net_name', 'unknown')}': "
                                    "xconnect requires is_l2only=true"
                                )
                            if self.ndfc_version is None:
                                invalid_params.append(
                                    f"Network '{net.get('net_name', 'unknown')}': "
                                    "cannot validate xconnect — NDFC version lookup failed"
                                )
                            elif not self._ndfc_version_gte("12.4.1"):
                                invalid_params.append(
                                    f"Network '{net.get('net_name', 'unknown')}': "
                                    f"xconnect requires NDFC >= 12.4.1 (current: {self.ndfc_version})"
                                )

                        if any(has_partial_dhcp_config(srvr) for srvr in [
                            dict(srvr_ip=net.get("dhcp_srvr1_ip"), srvr_vrf=net.get("dhcp_srvr1_vrf")),
                            dict(srvr_ip=net.get("dhcp_srvr2_ip"), srvr_vrf=net.get("dhcp_srvr2_vrf")),
                            dict(srvr_ip=net.get("dhcp_srvr3_ip"), srvr_vrf=net.get("dhcp_srvr3_vrf")),
                        ]):
                            invalid_params.append("DHCP server IP should be specified when DHCP server VRF is provided")

                        if net.get("dhcp_servers"):
                            dhcp_servers = net.get("dhcp_servers")
                            if len(dhcp_servers) > 16:
                                invalid_params.append("A maximum of 16 DHCP servers can be specified")
                            if any(has_partial_dhcp_config(srvr) for srvr in dhcp_servers):
                                invalid_params.append("DHCP server IP should be specified when DHCP server VRF is provided")

                        if self.dcnm_version == 11:
                            if net.get("netflow_enable") or net.get("intfvlan_nf_monitor") or net.get("vlan_nf_monitor"):
                                invalid_params.append("Netflow configurations are supported only on NDFC")

                        # Check if netflow monitors are specified without enabling netflow
                        netflow_enable = net.get("netflow_enable", False)
                        intfvlan_nf_monitor = net.get("intfvlan_nf_monitor")
                        vlan_nf_monitor = net.get("vlan_nf_monitor")

                        if not netflow_enable:
                            if intfvlan_nf_monitor:
                                invalid_params.append(
                                    f"Network '{net.get('net_name', 'unknown')}': intfvlan_nf_monitor "
                                    "(Interface VLAN Netflow Monitor) cannot be specified when netflow_enable is False or not set"
                                )
                            if vlan_nf_monitor:
                                invalid_params.append(
                                    f"Network '{net.get('net_name', 'unknown')}': vlan_nf_monitor "
                                    "(VLAN Netflow Monitor) cannot be specified when netflow_enable is False or not set"
                                )

                    self.validated.append(net)

                if invalid_params:
                    msg = "Invalid parameters in playbook: {0}".format("\n".join(invalid_params))
                    self.module.fail_json(msg=msg)

            else:
                state = self.params["state"]
                msg = None

                if state == "merged" or state == "replaced" or state == "query":
                    msg = "config: element is mandatory for this state {0}".format(state)

            if msg:
                self.module.fail_json(msg=msg)

    def handle_response(self, resp, op):
        caller = inspect.stack()[1][3]

        msg = "ENTERED. "
        msg += f"caller: {caller}. "
        msg += f"op: {op}"
        self.log.debug(msg)

        fail = False
        changed = True

        res = resp.copy()

        if op == "query_dcnm":
            # This if blocks handles responses to the query APIs against DCNM.
            # Basically all GET operations.
            #
            if res.get("ERROR") == "Not Found" and res["RETURN_CODE"] == 404:
                return True, False
            if res["RETURN_CODE"] != 200 or res["MESSAGE"] != "OK":
                return False, True
            return False, False

        # Responses to all other operations POST and PUT are handled here.
        # Accept both 200 (OK) and 207 (Multi-Status) for bulk operations
        if res.get("MESSAGE") not in ["OK", "Multi-Status"] or res["RETURN_CODE"] not in [200, 207]:
            fail = True
            changed = False
            return fail, changed
        if res.get("ERROR"):
            fail = True
            changed = False
        if op == "attach" and "is in use already" in str(res.values()):
            fail = True
            changed = False
        if op == "attach" and "Invalid interfaces" in str(res.values()):
            fail = True
            changed = True
        if op == "deploy" and "No switches PENDING for deployment" in str(res.values()) and "multi" not in self.fabric_type:
            # For parent fabrics, don't set changed=False as they will never have switches
            changed = False

        # Check for VLAN ID already in use errors in DATA section
        # This handles cases where RETURN_CODE is 200 but DATA contains error messages
        if op == "attach" and res.get("DATA") and isinstance(res["DATA"], dict):
            for key, value in res["DATA"].items():
                if isinstance(value, str) and "is already in use" in value.lower():
                    fail = True
                    changed = False
                    break
                # Check for multisite overlay link error
                if isinstance(value, str) and "multisite overlay link should be available to extend multisite" in value.lower():
                    fail = True
                    changed = False
                    break
        if op == "attach" and isinstance(res.get("DATA"), str):
            data_text = res["DATA"].lower()
            error_markers = ["failed", "error", "invalid", "exception", "unable"]
            if any(marker in data_text for marker in error_markers):
                fail = True
                changed = False

        return fail, changed

    def fail_after_writes(self, msg):
        """
        Fail from a point that earlier writes of the run may precede. A PVLAN
        request reports through failure(), with the acknowledged writes and the
        state read after the failure; other requests keep the plain message.
        """
        if getattr(self, "pvlan_request", False):
            self.failure(msg)
        self.module.fail_json(msg=msg)

    def failure(self, resp):
        caller = inspect.stack()[1][3]

        msg = "ENTERED. "
        msg += f"caller: {caller}. "
        self.log.debug(msg)

        resp = self.add_renamed_network_hint(resp)

        # Donot Rollback for Multi-site fabrics
        if self.is_ms_fabric or self.fabric_type != "standalone":
            self.failed_to_rollback = True
            self.module.fail_json(msg=resp)
            return

        # The overridden-style rollback below cannot tell implicit PVLAN
        # attachments from explicit ones, so it is not attempted for any network
        # of the request. Report the controller response and the current state
        # of the requested networks instead: the writes the controller
        # acknowledged and, separately, the state read after the failure.
        if getattr(self, "pvlan_request", False):
            self.failed_to_rollback = True
            res = copy.deepcopy(resp)
            if not isinstance(res, dict):
                res = {"DATA": res}
            res.update({"ROLLBACK_RESULT": "NOT ATTEMPTED - the request contains PVLAN networks; acknowledged writes remain applied"})
            self.module.fail_json(
                msg=res,
                changed=self.pvlan_changed(),
                acknowledged_writes=self.pvlan_acknowledged_writes(),
                pvlan_state=self.pvlan_read_state(),
                response=self.result["response"],
            )
            return

        # Implementing a per task rollback logic here so that we rollback ND to the have state
        # whenever there is a failure in any of the APIs.
        # The idea would be to run overridden state with want=have and have=dcnm_state
        self.want_create = self.have_create
        self.want_create_names = {net["networkName"] for net in self.want_create}
        self.want_attach = self.have_attach
        self.want_deploy = self.have_deploy

        self.have_create = []
        self.have_attach = []
        self.have_deploy = {}
        self.get_have()
        self.get_diff_override()

        self.push_to_remote(True)

        if self.failed_to_rollback:
            msg1 = "FAILED - Attempted rollback of the task has failed, may need manual intervention"
        else:
            msg1 = "SUCCESS - Attempted rollback of the task has succeeded"

        res = copy.deepcopy(resp)
        if isinstance(res, str):
            self.module.fail_json(msg=res)

        res.update({"ROLLBACK_RESULT": msg1})

        if not resp.get("DATA"):
            data = copy.deepcopy(resp.get("DATA"))
            if data.get("stackTrace"):
                data.update({"stackTrace": "Stack trace is hidden, use '-vvvvv' to print it"})
                res.update({"DATA": data})

        if self.module._verbosity >= 5:
            self.module.fail_json(msg=res)

        self.module.fail_json(msg=res)

    def dcnm_update_network_information(self, want, have, cfg):
        # Check if this is a replaced state with MSD child fabric
        is_replaced_multisite_child = (
            self.module.params["state"] == "replaced"
            and self.fabric_type in ["multisite_child", "multicluster_child"]
        )

        # MSD child configurable attributes (can be updated in replaced state):
        # dhcp_loopback_id, netflow_enable, vlan_nf_monitor, trm_enable,
        # multicast_group_address, l3gw_on_border

        # Update basic network information
        if cfg.get("vrf_name", None) is None:
            want["vrf"] = have["vrf"]

        if cfg.get("net_id", None) is None:
            want["networkId"] = have["networkId"]

        if cfg.get("net_template", None) is None:
            want["networkTemplate"] = have["networkTemplate"]

        if cfg.get("net_extension_template", None) is None:
            want["networkExtensionTemplate"] = have["networkExtensionTemplate"]

        json_to_dict_want = json.loads(want["networkTemplateConfig"])
        json_to_dict_have = json.loads(have["networkTemplateConfig"])

        # NDFC stores secondary gateways as a compact list.  In merged state,
        # clearing a middle slot while omitting later slots is ambiguous and
        # would remove a different gateway on the next idempotency pass.
        if self.module.params["state"] == "merged":
            secondary_keys = ["secondary_ip_gw1", "secondary_ip_gw2", "secondary_ip_gw3", "secondary_ip_gw4"]
            for index, key in enumerate(secondary_keys):
                if cfg.get(key, None) != "":
                    continue

                higher_have = []
                higher_omitted = []
                for higher_index, higher_key in enumerate(secondary_keys[index + 1:], start=index + 2):
                    if json_to_dict_have.get(f"secondaryGW{higher_index}", "") in ("", None):
                        continue
                    higher_have.append(higher_key)
                    if higher_key not in cfg:
                        higher_omitted.append(higher_key)

                if higher_have and higher_omitted:
                    msg = "Network '{0}': state merged cannot clear {1} while higher secondary gateway values exist and are omitted. ".format(
                        want["networkName"], key
                    )
                    msg += (
                        "NDFC stores secondary gateways as a compact list; specify the remaining secondary gateways "
                        "in order or use state replaced to declare the full desired set."
                    )
                    self.module.fail_json(msg=msg)

        # Update template configuration - common attributes
        if cfg.get("vlan_id", None) is None:
            json_to_dict_want["vlanId"] = json_to_dict_have["vlanId"]
            if json_to_dict_want["vlanId"] != "":
                json_to_dict_want["vlanId"] = int(json_to_dict_want["vlanId"])

        if cfg.get("routing_tag", None) is None:
            json_to_dict_want["tag"] = json_to_dict_have["tag"]
            if json_to_dict_want["tag"] != "":
                json_to_dict_want["tag"] = int(json_to_dict_want["tag"])

        if cfg.get("gw_ip_subnet", None) is None:
            json_to_dict_want["gatewayIpAddress"] = json_to_dict_have["gatewayIpAddress"]

        if cfg.get("is_l2only", None) is None:
            json_to_dict_want["isLayer2Only"] = json_to_dict_have["isLayer2Only"]
            if str(json_to_dict_want["isLayer2Only"]).lower() == "true":
                json_to_dict_want["isLayer2Only"] = True
            elif str(json_to_dict_want["isLayer2Only"]).lower() == "false":
                json_to_dict_want["isLayer2Only"] = False

        if cfg.get("vlan_name", None) is None:
            json_to_dict_want["vlanName"] = json_to_dict_have["vlanName"]

        if cfg.get("int_desc", None) is None:
            json_to_dict_want["intfDescription"] = json_to_dict_have["intfDescription"]

        if cfg.get("mtu_l3intf", None) is None:
            json_to_dict_want["mtu"] = json_to_dict_have["mtu"]
            if json_to_dict_want["mtu"] != "":
                json_to_dict_want["mtu"] = int(json_to_dict_want["mtu"])

        if cfg.get("arp_suppress", None) is None:
            json_to_dict_want["suppressArp"] = json_to_dict_have["suppressArp"]
            if str(json_to_dict_want["suppressArp"]).lower() == "true":
                json_to_dict_want["suppressArp"] = True
            elif str(json_to_dict_want["suppressArp"]).lower() == "false":
                json_to_dict_want["suppressArp"] = False

        # IPv6 and secondary gateway configuration
        if cfg.get("gw_ipv6_subnet", None) is None:
            json_to_dict_want["gatewayIpV6Address"] = json_to_dict_have["gatewayIpV6Address"]

        if cfg.get("secondary_ip_gw1", None) is None:
            json_to_dict_want["secondaryGW1"] = json_to_dict_have["secondaryGW1"]

        if cfg.get("secondary_ip_gw2", None) is None:
            json_to_dict_want["secondaryGW2"] = json_to_dict_have["secondaryGW2"]

        if cfg.get("secondary_ip_gw3", None) is None:
            json_to_dict_want["secondaryGW3"] = json_to_dict_have["secondaryGW3"]

        if cfg.get("secondary_ip_gw4", None) is None:
            json_to_dict_want["secondaryGW4"] = json_to_dict_have["secondaryGW4"]

        if self.fabric_type not in ["multisite_child", "multicluster_child"]:
            self.apply_secondary_gws_compat(json_to_dict_want)

        # Route target configuration (common for all fabric types)
        if cfg.get("route_target_both", None) is None:
            json_to_dict_want["rtBothAuto"] = json_to_dict_have["rtBothAuto"]
            if str(json_to_dict_want["rtBothAuto"]).lower() == "true":
                json_to_dict_want["rtBothAuto"] = True
            else:
                json_to_dict_want["rtBothAuto"] = False

        if cfg.get("net_name", None) is None:
            json_to_dict_want["networkName"] = json_to_dict_have["networkName"]

        # MSD child configurable attributes - grouped together
        # These can be modified in MSD child replaced state
        if not is_replaced_multisite_child:
            # DHCP servers configuration
            if cfg.get("dhcp_servers", None) is None:
                want_dhcp_servers = json.loads(json_to_dict_have["dhcpServers"] or "{}").get("dhcpServers", [])
                if len(want_dhcp_servers) < 3:
                    want_dhcp_servers += [None] * (3 - len(want_dhcp_servers))
                # For backward compatibility, if individual DHCP server fields are set in have,
                # use those values to populate want_dhcp_servers
                if json_to_dict_have["dhcpServerAddr1"] != "":
                    want_dhcp_servers[0] = dict(srvrAddr=json_to_dict_have["dhcpServerAddr1"], srvrVrf=json_to_dict_have["vrfDhcp"])
                # If individual DHCP server IP field is set in cfg, override corresponding entries in want_dhcp_servers
                if cfg.get("dhcp_srvr1_ip", None) is not None:
                    want_dhcp_servers[0].update({"srvrAddr": cfg.get("dhcp_srvr1_ip")})
                    # If individual DHCP server VRF field is set in cfg, override corresponding entries in want_dhcp_servers
                    if cfg.get("dhcp_srvr1_vrf", None) is not None:
                        want_dhcp_servers[0].update({"srvrVrf": cfg.get("dhcp_srvr1_vrf")})
                if json_to_dict_have["dhcpServerAddr2"] != "":
                    want_dhcp_servers[1] = dict(srvrAddr=json_to_dict_have["dhcpServerAddr2"], srvrVrf=json_to_dict_have["vrfDhcp2"])
                if cfg.get("dhcp_srvr2_ip", None) is not None:
                    want_dhcp_servers[1].update({"srvrAddr": cfg.get("dhcp_srvr2_ip")})
                    if cfg.get("dhcp_srvr2_vrf", None) is not None:
                        want_dhcp_servers[1].update({"srvrVrf": cfg.get("dhcp_srvr2_vrf")})
                if json_to_dict_have["dhcpServerAddr3"] != "":
                    want_dhcp_servers[2] = dict(srvrAddr=json_to_dict_have["dhcpServerAddr3"], srvrVrf=json_to_dict_have["vrfDhcp3"])
                if cfg.get("dhcp_srvr3_ip", None) is not None:
                    want_dhcp_servers[2].update({"srvrAddr": cfg.get("dhcp_srvr3_ip")})
                    if cfg.get("dhcp_srvr3_vrf", None) is not None:
                        want_dhcp_servers[2].update({"srvrVrf": cfg.get("dhcp_srvr3_vrf")})
                want_dhcp_servers = [srvr for srvr in want_dhcp_servers if srvr is not None]
                if want_dhcp_servers == []:
                    json_to_dict_want["dhcpServers"] = ""
                else:
                    json_to_dict_want["dhcpServers"] = json.dumps(dict(dhcpServers=want_dhcp_servers), separators=(",", ":"))

            # Remove individual DHCP server fields before sending networkTemplateConfig to controller
            del json_to_dict_want["dhcpServerAddr1"]
            del json_to_dict_want["dhcpServerAddr2"]
            del json_to_dict_want["dhcpServerAddr3"]
            del json_to_dict_want["vrfDhcp"]
            del json_to_dict_want["vrfDhcp2"]
            del json_to_dict_want["vrfDhcp3"]

            # DHCP loopback configuration
            if cfg.get("dhcp_loopback_id", None) is None:
                json_to_dict_want["loopbackId"] = json_to_dict_have["loopbackId"]

            # TRM enable configuration
            if cfg.get("trm_enable", None) is None:
                json_to_dict_want["trmEnabled"] = json_to_dict_have["trmEnabled"]
                if str(json_to_dict_want["trmEnabled"]).lower() == "true":
                    json_to_dict_want["trmEnabled"] = True
                else:
                    json_to_dict_want["trmEnabled"] = False

            # L3 gateway on border configuration
            if cfg.get("l3gw_on_border", None) is None:
                json_to_dict_want["enableL3OnBorder"] = json_to_dict_have["enableL3OnBorder"]
                if str(json_to_dict_want["enableL3OnBorder"]).lower() == "true":
                    json_to_dict_want["enableL3OnBorder"] = True
                else:
                    json_to_dict_want["enableL3OnBorder"] = False

            # Multicast configuration (skip for MS fabric)
            if self.is_ms_fabric is False and cfg.get("multicast_group_address", None) is None:
                json_to_dict_want["mcastGroup"] = json_to_dict_have["mcastGroup"]

            # NetFlow configuration (version 12+ only)
            if self.dcnm_version > 11:
                if cfg.get("netflow_enable", None) is None:
                    json_to_dict_want["ENABLE_NETFLOW"] = json_to_dict_have["ENABLE_NETFLOW"]
                    if str(json_to_dict_want["ENABLE_NETFLOW"]).lower() == "true":
                        json_to_dict_want["ENABLE_NETFLOW"] = True
                    else:
                        json_to_dict_want["ENABLE_NETFLOW"] = False

                if cfg.get("vlan_nf_monitor", None) is None:
                    json_to_dict_want["VLAN_NETFLOW_MONITOR"] = json_to_dict_have["VLAN_NETFLOW_MONITOR"]

        # NetFlow SVI monitor configuration (common for all fabric types, version 12+ only)
        if self.dcnm_version > 11 and cfg.get("intfvlan_nf_monitor", None) is None:
            json_to_dict_want["SVI_NETFLOW_MONITOR"] = json_to_dict_have["SVI_NETFLOW_MONITOR"]

        # Preserve controller-returned XConnect intent when it is omitted from
        # a merged request. Read-side preservation must not depend on a version
        # lookup succeeding.
        if (
            cfg.get("xconnect", None) is None
            and "xconnect" in json_to_dict_have
        ):
            json_to_dict_want["xconnect"] = json_to_dict_have["xconnect"]
            if str(json_to_dict_want["xconnect"]).lower() == "true":
                json_to_dict_want["xconnect"] = True
            else:
                json_to_dict_want["xconnect"] = False

        # Preserve the controller-returned ACL for merged updates when the
        # playbook omits it. This is intentionally independent of the patch
        # gate so an ordinary update cannot erase intent created elsewhere.
        if (
            self.fabric_type not in ["multisite_child", "multicluster_child"]
            and cfg.get("ipv4_acl_in", None) is None
            and self._has_ipv4_acl_in(json_to_dict_have)
        ):
            json_to_dict_want[self.IPV4_ACL_IN_TEMPLATE_KEY] = self._get_ipv4_acl_in(
                json_to_dict_have
            )
            json_to_dict_want.pop(self.IPV4_ACL_IN_LEGACY_TEMPLATE_KEY, None)

        want.update({"networkTemplateConfig": json.dumps(json_to_dict_want)})

    def finalize_secondary_gws_compat(self):
        """Validate new merged networks after omitted slots are restored."""

        if self.params["state"] != "merged":
            return

        if self.fabric_type in ["multisite_child", "multicluster_child"]:
            return

        have_names = {have["networkName"] for have in self.have_create}

        for net in self.want_create:
            if net["networkName"] in have_names:
                continue

            template_conf = json.loads(net["networkTemplateConfig"])
            self.apply_secondary_gws_compat(template_conf)
            net["networkTemplateConfig"] = json.dumps(template_conf)

    def update_want(self):
        """
        Routine to compare want and have and make approriate changes to want. This routine checks the existing
        information with the config from playbook and populates the payloads in self.want apropriately.
        This routine updates self.want with final paylload information after comparing self.want and self.have and
        the playbook information.

        Parameters:
            None

        Returns:
            None
        """

        # For child fabrics, copy have attachments to want attachments since child fabrics don't support attachments in config
        if self.fabric_type in ["multisite_child", "multicluster_child"]:
            # Copy have attachments to want attachments for child fabrics
            self.want_attach = copy.deepcopy(self.have_attach)

        # only for 'merged' state we need to update the objects that are not included in playbook with
        # values from self.have.
        # Also for 'replaced' state when MSD exists and is child, we need to ignore certain attributes

        state = self.module.params["state"]
        if state == "merged":
            # Normal merged state processing
            pass
        elif state == "replaced" and self.fabric_type in ["multisite_child", "multicluster_child"]:
            # For MSD child in replaced state, we need special handling
            pass
        else:
            return

        if self.want_create == []:
            return

        have_create_by_name = {}
        for have in self.have_create:
            have_create_by_name.setdefault(have["networkName"], have)
        config_by_name = {}
        for cfg in self.config:
            config_by_name.setdefault(cfg["net_name"], cfg)

        for net in self.want_create:

            # Get the matching have to copy values if required
            match_have = have_create_by_name.get(net["networkName"])
            if match_have is None:
                continue

            # Get the network from self.config to check if a particular object is included or not
            match_cfg = config_by_name.get(net["networkName"])
            if match_cfg is None:
                continue

            self.dcnm_update_network_information(net, match_have, match_cfg)

    @classmethod
    def pvlan_type_of(cls, network):
        """Return Primary, Isolated or Community for a PVLAN network object, otherwise None."""
        if not isinstance(network, dict):
            return None
        return cls.PVLAN_TYPES.get(str(network.get("type") or "").lower())

    def pvlan_kind(self, name):
        """Return the PVLAN type of a network known to this request, otherwise None."""
        info = getattr(self, "pvlan_eff", {}).get(name) or getattr(self, "pvlan_index", {}).get(name)
        return info.get("type") if info else None

    def pvlan_name_for_id(self, network_id):
        """Return the name of the network with this networkId, preferring the request."""
        for table in (getattr(self, "pvlan_eff", {}), getattr(self, "pvlan_index", {})):
            for name, info in table.items():
                if network_id is not None and info.get("networkId") == network_id:
                    return name
        return None

    def pvlan_primary_name(self, name):
        """Return the primary network name of a secondary network."""
        info = getattr(self, "pvlan_eff", {}).get(name)
        if info and info.get("primary"):
            return info["primary"]
        info = info or getattr(self, "pvlan_index", {}).get(name) or {}
        return self.pvlan_name_for_id(info.get("primaryNetworkId"))

    def pvlan_switch_label(self, serial):
        for ip_address, ser in self.ip_sn.items():
            if ser == serial:
                return f"{ip_address} ({serial})"
        return serial

    def pvlan_read_attachment_rows(self, names, during_prepare=False):
        """Return current attachment rows keyed by (networkName, switch serial)."""
        path = self.paths["GET_NET_ATTACH"].format(self.fabric, ",".join(names))
        resp = dcnm_send(self.module, "GET", path)
        missing, not_ok = self.handle_response(resp, "query_dcnm")
        if missing or not_ok or not isinstance(resp.get("DATA"), list):
            if during_prepare:
                self.module.fail_json(msg=f"Unable to read the attachments of PVLAN networks {', '.join(names)}: {resp}")
            self.failure(resp)
        rows = {}
        for entry in resp["DATA"]:
            for row in entry.get("lanAttachList") or []:
                rows[(row.get("networkName") or entry.get("networkName"), row.get("switchSerialNo"))] = row
        return rows

    def pvlan_secondary_violations(self, name, net_type, cfg, raw):
        """Return the playbook keys that Pvlan_Secondary_Network cannot carry."""
        violations = []
        for key in self.PVLAN_SECONDARY_FORBIDDEN_KEYS:
            if raw.get(key) is None:
                continue
            value = cfg.get(key)
            if value is False or value == "" or value == []:
                continue
            violations.append(key)
        for key in ("net_template", "net_extension_template"):
            if raw.get(key) not in (None, "", self.PVLAN_SECONDARY_TEMPLATE):
                violations.append(key)
        if not violations:
            return []
        return [
            f"Network '{name}': {', '.join(violations)} cannot be set on a {net_type.lower()} network; "
            f"the {self.PVLAN_SECONDARY_TEMPLATE} template does not declare it"
        ]

    def pvlan_resolve_primary(self, name, primary, eff, index, regular_requested, delete_names):
        """Resolve pvlan_primary to the primary networkId. Return (network_id, error)."""
        if primary == name:
            return None, f"Network '{name}': pvlan_primary cannot refer to the network itself"
        if primary in eff:
            if eff[primary]["type"] != "Primary":
                return None, f"Network '{name}': pvlan_primary '{primary}' is not a primary network"
            return eff[primary]["networkId"], None
        if primary in regular_requested:
            return None, f"Network '{name}': pvlan_primary '{primary}' is not a primary network"
        info = index.get(primary)
        if info is None:
            return None, f"Network '{name}': pvlan_primary '{primary}' was not found in the request or in fabric {self.fabric}"
        if info["type"] != "Primary":
            return None, f"Network '{name}': pvlan_primary '{primary}' is not a primary network"
        if primary in delete_names:
            return None, f"Network '{name}': pvlan_primary '{primary}' is removed by this request"
        return info["networkId"], None

    def pvlan_prepare(self):
        """
        # Summary

        Resolve and validate PVLAN intent for the whole request.

        Runs after the read phase and before any diff, so a PVLAN error cannot
        follow a controller write. A request that touches no PVLAN network
        returns without an additional controller request.
        """
        state = self.params["state"]
        if state == "query":
            return

        config_by_name = {}
        raw_by_name = {}
        for cfg in self.validated:
            config_by_name.setdefault(cfg["net_name"], cfg)
        for cfg in self.config or []:
            raw_by_name.setdefault(cfg.get("net_name"), cfg)
        have_by_name = {}
        for have in self.have_create:
            have_by_name.setdefault(have["networkName"], have)
        want_by_name = {}
        for want in self.want_create:
            want_by_name.setdefault(want["networkName"], want)

        requested = state != "deleted" and any(
            cfg.get(key) is not None for cfg in config_by_name.values() for key in self.PVLAN_INPUT_KEYS
        )
        if not requested and not any(self.pvlan_type_of(have) for have in self.have_create):
            return

        # The read phase already covers every network for overridden and for
        # deleted without config; otherwise read the fabric list once.
        if state == "overridden" or (state == "deleted" and not self.config):
            networks = self.have_create
        else:
            resp = dcnm_send(self.module, "GET", self.paths["GET_NET"].format(self.fabric))
            missing_fabric, not_ok = self.handle_response(resp, "query_dcnm")
            if missing_fabric or not_ok:
                self.module.fail_json(msg=f"Unable to read the networks of fabric {self.fabric} to resolve PVLAN networks: {resp}")
            networks = resp.get("DATA") or []
        index = {}
        for net in networks:
            if net.get("networkName"):
                index[net["networkName"]] = {
                    "type": self.pvlan_type_of(net),
                    "networkId": net.get("networkId"),
                    "primaryNetworkId": net.get("primaryNetworkId"),
                }

        if state == "deleted":
            delete_names = set(have_by_name) if not self.config else {name for name in config_by_name if name in have_by_name}
        elif state == "overridden":
            delete_names = {name for name in have_by_name if name not in want_by_name}
        else:
            delete_names = set()

        errors = []
        eff = {}
        regular_requested = set()
        if state != "deleted":
            for name, cfg in config_by_name.items():
                have = have_by_name.get(name)
                requested_type = self.PVLAN_TYPES.get(cfg.get("pvlan_type") or "")
                have_type = self.pvlan_type_of(have)
                if have is None and requested_type is None:
                    if cfg.get("pvlan_primary") is not None:
                        errors.append(f"Network '{name}': pvlan_primary requires pvlan_type isolated or community")
                    regular_requested.add(name)
                elif have is None:
                    missing = [key for key in ("net_id", "vlan_id") if cfg.get(key) is None]
                    if missing:
                        errors.append(f"Network '{name}': a new PVLAN network requires {' and '.join(missing)}")
                    eff[name] = {"type": requested_type, "networkId": cfg.get("net_id"), "new": True}
                elif requested_type is not None and requested_type != have_type:
                    current = have_type.lower() if have_type else "regular"
                    errors.append(f"Network '{name}': cannot change the network type from {current} to {requested_type.lower()}")
                elif have_type is None:
                    if cfg.get("pvlan_primary") is not None:
                        errors.append(f"Network '{name}': pvlan_primary is valid only for isolated or community networks")
                    regular_requested.add(name)
                else:
                    eff[name] = {
                        "type": have_type,
                        "networkId": have.get("networkId"),
                        "new": False,
                        "have_primary_id": have.get("primaryNetworkId"),
                    }

            for name, info in eff.items():
                cfg = config_by_name[name]
                if info["type"] == "Primary":
                    info["primary"] = None
                    info["primaryNetworkId"] = -1
                    if cfg.get("pvlan_primary") is not None:
                        errors.append(f"Network '{name}': pvlan_primary is valid only for isolated or community networks")
                    want = want_by_name.get(name, {})
                    if self.PVLAN_SECONDARY_TEMPLATE in (want.get("networkTemplate"), want.get("networkExtensionTemplate")):
                        errors.append(f"Network '{name}': a primary network cannot use the {self.PVLAN_SECONDARY_TEMPLATE} template")
                    continue

                errors.extend(self.pvlan_secondary_violations(name, info["type"], cfg, raw_by_name.get(name, {})))
                primary = cfg.get("pvlan_primary")
                if primary is None:
                    if info["new"]:
                        errors.append(f"Network '{name}': pvlan_primary is required for {info['type'].lower()} networks")
                        continue
                    info["primaryNetworkId"] = info["have_primary_id"]
                    info["primary"] = None
                    continue
                primary_id, error = self.pvlan_resolve_primary(name, primary, eff, index, regular_requested, delete_names)
                if error:
                    errors.append(error)
                    continue
                if not info["new"] and primary_id != info["have_primary_id"]:
                    errors.append(
                        f"Network '{name}': cannot change pvlan_primary of an existing network "
                        f"(current primary networkId {info['have_primary_id']}, requested '{primary}')"
                    )
                    continue
                info["primary"] = primary
                info["primaryNetworkId"] = primary_id

        self.pvlan_eff = eff
        self.pvlan_index = index
        for info in eff.values():
            if info["type"] != "Primary" and not info.get("primary"):
                info["primary"] = self.pvlan_name_for_id(info.get("primaryNetworkId"))

        # Pvlan_Secondary_Network allows one isolated network per primary.
        isolated = {}
        for name, info in eff.items():
            if info["type"] == "Isolated" and info.get("primaryNetworkId") not in (None, -1):
                isolated.setdefault(info["primaryNetworkId"], set()).add(name)
        for name, info in index.items():
            if info["type"] == "Isolated" and name not in eff and name not in delete_names:
                isolated.setdefault(info["primaryNetworkId"], set()).add(name)
        for primary_id, names in isolated.items():
            if len(names) > 1:
                errors.append(
                    f"Primary network '{self.pvlan_name_for_id(primary_id) or primary_id}' can have one isolated "
                    f"network; the request would leave {', '.join(sorted(names))}"
                )

        if eff and state != "deleted":
            nv_pairs = (self.fabric_det or {}).get("nvPairs") or {}
            enable_pvlan = nv_pairs.get("ENABLE_PVLAN")
            if not (enable_pvlan is True or str(enable_pvlan).strip().lower() == "true"):
                errors.append(f"Fabric {self.fabric}: PVLAN networks require ENABLE_PVLAN true in the fabric settings (current value: {enable_pvlan!r})")

        want_attach_by_name = {}
        for entry in self.want_attach:
            want_attach_by_name.setdefault(entry["networkName"], entry)
        self.pvlan_want_serials = {}
        for name in eff:
            serials = set()
            for item in (want_attach_by_name.get(name) or {}).get("lanAttachList", []):
                serials.add(item["serialNumber"])
                if item.get("torports"):
                    errors.append(f"Network '{name}': tor_ports are not supported for PVLAN networks")
                for port in (item.get("switchPorts") or "").split(","):
                    if port and not self.PVLAN_PORT_NAME.match(port):
                        errors.append(
                            f"Network '{name}': port {port} on switch {self.pvlan_switch_label(item['serialNumber'])} is not an "
                            "Ethernet or Port-channel interface; attach a vPC by naming the port-channel of each peer"
                        )
            self.pvlan_want_serials[name] = serials

        have_attach_by_name = {}
        for entry in self.have_attach:
            have_attach_by_name.setdefault(entry["networkName"], entry)

        # Family closure. NDFC adds a primary on every switch where one of its
        # secondaries is attached, and adds an attached secondary on every
        # switch where its primary is then attached. Neither row is marked, so
        # replaced/overridden keep them instead of detaching them as extras.
        keep = {}
        if state in ("replaced", "overridden"):
            family = {}
            for name, info in index.items():
                if info["type"] in ("Isolated", "Community") and name not in delete_names:
                    family.setdefault(info["primaryNetworkId"], set()).add(name)
            for name, info in eff.items():
                if info["type"] != "Primary":
                    family.setdefault(info.get("primaryNetworkId"), set()).add(name)
            involved = set()
            for name, info in eff.items():
                primary_id = info["networkId"] if info["type"] == "Primary" else info.get("primaryNetworkId")
                involved |= family.get(primary_id, set())
                involved.add(self.pvlan_name_for_id(primary_id) or name)
            current = {}
            unread = sorted(name for name in involved if name not in have_attach_by_name and name in index and name not in delete_names)
            for name in involved:
                for row in (have_attach_by_name.get(name) or {}).get("lanAttachList", []):
                    if row.get("isAttached"):
                        current.setdefault(name, set()).add(row["serialNumber"])
            if unread:
                for (name, serial), row in self.pvlan_read_attachment_rows(unread, during_prepare=True).items():
                    if row.get("isLanAttached"):
                        current.setdefault(name, set()).add(serial)

            def desired(name):
                if name in eff:
                    return self.pvlan_want_serials.get(name, set())
                return current.get(name, set())

            for name, info in eff.items():
                if info["type"] == "Primary":
                    serials = set()
                    for secondary in family.get(info["networkId"], set()):
                        serials |= desired(secondary)
                    keep[name] = serials
            for name, info in eff.items():
                if info["type"] == "Primary" or not self.pvlan_want_serials.get(name):
                    continue
                primary = self.pvlan_name_for_id(info.get("primaryNetworkId"))
                staying = desired(primary) | keep.get(primary, set())
                keep[name] = current.get(name, set()) & staying
        self.pvlan_keep = keep

        # NDFC refuses to delete a primary that a secondary still references.
        for name in sorted(delete_names):
            info = index.get(name) or {}
            if info.get("type") != "Primary":
                continue
            survivors = sorted(
                other for other, other_info in index.items()
                if other_info["type"] in ("Isolated", "Community")
                and other_info["primaryNetworkId"] == info["networkId"]
                and other not in delete_names
            )
            if survivors:
                errors.append(f"Network '{name}': cannot delete a primary network while {', '.join(survivors)} reference it")

        # diff_for_create() fails on these after get_diff_merge() may have sent
        # an automatic-ID POST, so check the whole request here.
        if state != "deleted":
            for want in self.want_create:
                have = have_by_name.get(want["networkName"])
                if not have:
                    continue
                if want.get("networkId") and want["networkId"] != have["networkId"]:
                    errors.append("networkId can not be updated on existing network: {0}".format(want["networkName"]))
                if have.get("vrf") != want.get("vrf"):
                    errors.append(
                        "The network {0} existing already can not change"
                        " the VRF association from vrf:{1} to vrf:{2}".format(want["networkName"], have.get("vrf"), want.get("vrf"))
                    )

        if errors:
            self.module.fail_json(msg="Invalid PVLAN network configuration:\n{0}".format("\n".join(errors)))

        for want in self.want_create:
            info = eff.get(want["networkName"])
            if not info:
                continue
            want["type"] = info["type"]
            want["primaryNetworkId"] = info["primaryNetworkId"]
            if info["type"] != "Primary":
                want["networkTemplate"] = self.PVLAN_SECONDARY_TEMPLATE
                want["networkExtensionTemplate"] = self.PVLAN_SECONDARY_TEMPLATE
                want["vrf"] = "NA"
                template_conf = json.loads(want["networkTemplateConfig"])
                template_conf["tag"] = ""
                template_conf["isLayer2Only"] = True
                want["networkTemplateConfig"] = json.dumps(template_conf)

        self.pvlan_delete_names = delete_names
        self.pvlan_detached = {}
        self.pvlan_request = True

    def pvlan_plan_pins(self):
        """
        Re-attach a primary before a secondary detach on a switch where the
        primary stays wanted.

        The primary may have been added implicitly with the secondary, and the
        readback cannot tell. Attaching it first makes it explicit, so the
        secondary detach cannot take it away.
        """
        if not getattr(self, "pvlan_request", False):
            return

        detached = {}
        for entry in list(self.diff_attach) + list(self.diff_detach):
            if self.pvlan_kind(entry["networkName"]) not in ("Isolated", "Community"):
                continue
            primary = self.pvlan_primary_name(entry["networkName"])
            for item in entry["lanAttachList"]:
                if not item.get("deployment"):
                    detached.setdefault(primary, set()).add(item["serialNumber"])

        have_attach_by_name = {}
        for entry in self.have_attach:
            have_attach_by_name.setdefault(entry["networkName"], entry)
        diff_attach_by_name = {}
        for entry in self.diff_attach:
            diff_attach_by_name.setdefault(entry["networkName"], entry)
        no_deploy = self.get_no_deploy_net_names()

        for primary in sorted(name for name in detached if name in self.pvlan_eff):
            for serial in sorted(detached[primary] & self.pvlan_want_serials.get(primary, set())):
                entry = diff_attach_by_name.get(primary)
                planned = [
                    item for item in (entry or {}).get("lanAttachList", [])
                    if item["serialNumber"] == serial and item.get("deployment")
                ]
                if planned:
                    for item in planned:
                        item["_pvlan_pin"] = True
                    continue
                row = next(
                    (
                        row for row in (have_attach_by_name.get(primary) or {}).get("lanAttachList", [])
                        if row["serialNumber"] == serial and row.get("isAttached")
                    ),
                    None,
                )
                if row is None:
                    continue
                pin = copy.deepcopy(row)
                pin.pop("isAttached", None)
                pin.update({"switchPorts": "", "detachSwitchPorts": "", "deployment": True})
                pin.update({"is_deploy": primary not in no_deploy, "_pvlan_pin": True})
                if entry is None:
                    entry = {"networkName": primary, "lanAttachList": []}
                    self.diff_attach.append(entry)
                    diff_attach_by_name[primary] = entry
                entry["lanAttachList"].append(pin)

    def pvlan_failed_items(self, resp):
        """Return the items of an attachment response that did not succeed, even under HTTP 200."""
        data = resp.get("DATA") if isinstance(resp, dict) else None
        failed = []
        if isinstance(data, dict):
            for key, value in data.items():
                text = str(value).strip()
                upper = text.upper()
                if not upper.startswith("SUCCESS") or any(marker in upper for marker in ("FAIL", "ERROR", "INVALID", "NOT ALLOWED")):
                    failed.append({key: text})
        return failed

    def pvlan_send_attachments(self, entries, detach_step, strict):
        """Send one attachments POST and stop on any failed item."""
        path = self.paths["GET_NET"].format(self.fabric) + "/attachments"
        self.update_ms_fabric(entries)
        for d_a in entries:
            for v_a in d_a["lanAttachList"]:
                v_a.pop("_pvlan_pin", None)
                if v_a.get("is_deploy"):
                    del v_a["is_deploy"]
                if not detach_step:
                    v_a.pop("_svi_supplied", None)
                self.normalize_attachment_torports_for_payload(v_a)

        attachment_count = sum(len(entry.get("lanAttachList", [])) for entry in entries)
        retry_count = 1 if detach_step else max(attachment_count * 30, 500)
        update_in_progress = False
        for attempt in range(0, retry_count):
            resp = dcnm_send(self.module, "POST", path, json.dumps(entries))
            update_in_progress = False
            data = resp.get("DATA", {})
            values = data.values() if isinstance(data, dict) else (data if isinstance(data, list) else [data])
            for value in values:
                if re.search(r"Failed.*Please try after some time", str(value)):
                    update_in_progress = True
            if not update_in_progress or detach_step:
                break
            time.sleep(1)

        self.result["response"].append(resp)
        fail, self.result["changed"] = self.handle_response(resp, "attach")
        failed = self.pvlan_failed_items(resp) if strict else []
        if fail or failed or (update_in_progress and not detach_step):
            res = copy.deepcopy(resp)
            if failed:
                res["FAILED_ITEMS"] = failed
            self.failure(res)

    def pvlan_push_attachments(self, payload, detach_step):
        """
        # Summary

        Send attachment changes in PVLAN dependency order.

        1. pinned primary attaches
        2. port detaches of PVLAN switch detaches
        3. regular items and secondary detaches
        4. primary detaches still needed after a fresh read
        5. primary attaches
        6. secondary attaches

        A PVLAN switch detach of a row that still holds ports is sent as a
        port detach first and then a switch detach without ports, the order
        measured on the controller. The port detach of a vPC switch also names
        its peer (pvlan_port_detach_peers).

        A primary row that NDFC added with a secondary reads isLanAttached
        false right after that secondary detach; its detach is not sent.
        """
        companions = self.pvlan_port_detach_peers(payload)[0]
        items = []
        if detach_step:
            # Pins must precede every secondary detach of this run.
            for entry in self.diff_attach:
                for item in [item for item in entry["lanAttachList"] if item.get("_pvlan_pin")]:
                    items.append((entry, item, 0))
                    entry["lanAttachList"].remove(item)
            self.diff_attach[:] = [entry for entry in self.diff_attach if entry["lanAttachList"]]

        for entry in payload:
            kind = self.pvlan_kind(entry["networkName"])
            for item in entry["lanAttachList"]:
                if kind is not None and not item.get("deployment") and item.get("switchPorts"):
                    # Copies: the planned diff keeps the row as it was read.
                    port_detach = copy.deepcopy(item)
                    port_detach.update({"switchPorts": "", "detachSwitchPorts": item["switchPorts"], "deployment": True})
                    items.append((entry, port_detach, 1))
                    peer = companions.pop((entry["networkName"], item.get("serialNumber")), None)
                    if peer is not None:
                        items.append((entry, peer, 1))
                    item = dict(copy.deepcopy(item), switchPorts="")
                if item.get("_pvlan_pin"):
                    phase = 0
                elif kind is None:
                    phase = 2
                elif kind == "Primary":
                    phase = 4 if item.get("deployment") else 3
                else:
                    phase = 5 if item.get("deployment") else 2
                    if not item.get("deployment"):
                        primary = self.pvlan_primary_name(entry["networkName"])
                        self.pvlan_detached.setdefault(primary, set()).add(item.get("serialNumber"))
                items.append((entry, item, phase))

        for phase in range(6):
            selected = [(entry, item) for entry, item, item_phase in items if item_phase == phase]
            if phase == 3 and selected:
                selected = self.pvlan_filter_primary_detaches(selected)
            if not selected:
                continue
            entries = []
            by_entry = {}
            for entry, item in selected:
                if id(entry) not in by_entry:
                    new_entry = {key: value for key, value in entry.items() if key != "lanAttachList"}
                    new_entry["lanAttachList"] = []
                    by_entry[id(entry)] = new_entry
                    entries.append(new_entry)
                by_entry[id(entry)]["lanAttachList"].append(item)
            strict = any(self.pvlan_kind(entry["networkName"]) for entry in entries)
            self.pvlan_send_attachments(entries, detach_step, strict)

    def pvlan_port_detach_peers(self, payload):
        """
        # Summary

        Return the vPC peer rows the port detach step must name, keyed by
        (network, serial of the switch whose ports are detached), and the
        peer identity problems found.

        The controller refused the port detach of one vPC switch whose peer
        was not named for the same network in the same request (measured).
        As in the peer completion of diff_for_attach_deploy, the peer row is
        re-sent attached, without ports and without a port detach, so its own
        ports stay. A peer with its own port detach in the step needs no row.
        A peer that is not attached to the network is not added.
        """
        companions, problems = {}, []
        have_rows = {}
        for entry in self.have_attach:
            for row in entry.get("lanAttachList") or []:
                if row.get("isAttached"):
                    have_rows.setdefault((entry["networkName"], row.get("serialNumber")), row)
        for entry in payload:
            name = entry["networkName"]
            if self.pvlan_kind(name) is None:
                continue
            split = [item for item in entry["lanAttachList"] if not item.get("deployment") and item.get("switchPorts")]
            for item in split:
                serial = item.get("serialNumber")
                inventory = next((self.inventory_data[ip] for ip, sn in self.ip_sn.items() if sn == serial), {})
                peer = inventory.get("peerSerialNumber") if inventory.get("isVpcConfigured") is True else None
                listed = item.get("peerSerialNo")
                if inventory.get("isVpcConfigured") is True and not peer:
                    problems.append(f"{name} on switch {self.pvlan_switch_label(serial)}: the inventory lists the switch as vPC without a peer serial")
                    continue
                if listed and listed != peer:
                    problems.append(
                        f"{name} on switch {self.pvlan_switch_label(serial)}: the attachment names vPC peer {listed}, the inventory "
                        f"names {peer or 'no vPC peer'}"
                    )
                    continue
                if not peer or any(other.get("serialNumber") == peer for other in split):
                    continue
                row = next((other for other in entry["lanAttachList"] if other.get("serialNumber") == peer), None) or have_rows.get((name, peer))
                if row is None:
                    continue
                companion = copy.deepcopy(row)
                for key in ("isAttached", "_pvlan_pin"):
                    companion.pop(key, None)
                companion.update({"switchPorts": "", "detachSwitchPorts": "", "deployment": True})
                companions[(name, serial)] = companion
        return companions, problems

    def pvlan_check_port_detach_peers(self):
        """Refuse, before any write, a port detach whose vPC peer identity is missing or inconsistent."""
        if not getattr(self, "pvlan_request", False):
            return
        problems = []
        for payload in (self.diff_detach, self.diff_attach):
            problems += self.pvlan_port_detach_peers(payload or [])[1]
        if problems:
            self.module.fail_json(msg="PVLAN port detach refused before any write: " + "; ".join(problems))

    def pvlan_filter_primary_detaches(self, selected):
        """Drop primary detaches for rows that NDFC already removed with their secondary."""
        checked = sorted({entry["networkName"] for entry, item in selected if item.get("serialNumber") in self.pvlan_detached.get(entry["networkName"], set())})
        if not checked:
            return selected
        rows = self.pvlan_read_attachment_rows(checked)
        kept = []
        for entry, item in selected:
            name = entry["networkName"]
            serial = item.get("serialNumber")
            if name in checked and serial in self.pvlan_detached.get(name, set()):
                row = rows.get((name, serial))
                if not row or not row.get("isLanAttached"):
                    self.result["warnings"].append(
                        f"PVLAN primary {name} on switch {self.pvlan_switch_label(serial)} was removed with its "
                        "secondary networks; no separate detach was sent."
                    )
                    continue
            kept.append((entry, item))
        return kept

    def pvlan_family(self, name):
        """Return the primary of a PVLAN network and every secondary of that primary."""
        primary = name if self.pvlan_kind(name) == "Primary" else self.pvlan_primary_name(name)
        if not primary:
            return {name}
        primary_id = (self.pvlan_eff.get(primary) or self.pvlan_index.get(primary) or {}).get("networkId")
        family = {primary, name}
        for table in (self.pvlan_index, self.pvlan_eff):
            for other, info in table.items():
                if info.get("type") in ("Isolated", "Community") and primary_id is not None and info.get("primaryNetworkId") == primary_id:
                    family.add(other)
        return family

    def pvlan_saved_removal(self, state):
        """True for a row whose detach is saved but not deployed."""
        return bool(state) and not state[0] and str(state[1] or "").upper() in self.PVLAN_SAVED_REMOVAL_STATES

    def pvlan_row_pending(self, state):
        """True for a row with saved work that a deploy of its network on that switch would push."""
        if not state:
            return False
        if state[0]:
            return str(state[1] or "").upper() not in ("DEPLOYED", "IN-SYNC", "NA", "")
        return self.pvlan_saved_removal(state)

    def pvlan_row_states(self, names, during_prepare=False):
        """Read the attachment rows of these networks as {(networkName, serial): (isLanAttached, lanAttachState)}."""
        rows = self.pvlan_read_attachment_rows(sorted(names), during_prepare=during_prepare)
        return {key: (bool(row.get("isLanAttached")), row.get("lanAttachState")) for key, row in rows.items()}

    def pvlan_plan_removal_deploys(self):
        """
        # Summary

        Plan the deploy of removals of the PVLAN networks in a merged, replaced
        or overridden request.

        A detach leaves the row isLanAttached false and PENDING (OUT-OF-SYNC
        after a config-preview) with its configuration still on the switch
        until the network is deployed there. The diff does not see that row,
        so the deploy of the run would not include it. For every requested
        PVLAN network with deploy true, plan the switches where this run
        detaches it and the switches where a saved removal is outstanding, and
        on those switches the saved removals of the same family.
        """
        if not getattr(self, "pvlan_request", False):
            return
        no_deploy = self.get_no_deploy_net_names()
        removals = {}
        for entry in self.diff_attach:
            if entry["networkName"] not in self.pvlan_eff or entry["networkName"] in no_deploy:
                continue
            for item in entry["lanAttachList"]:
                if not item.get("deployment"):
                    removals.setdefault(entry["networkName"], set()).add(item["serialNumber"])
        for (name, serial), state in self.have_attach_state.items():
            if name not in self.pvlan_eff or name in no_deploy or serial in self.pvlan_want_serials.get(name, set()):
                continue
            if self.pvlan_saved_removal(state):
                removals.setdefault(name, set()).add(serial)

        family = {name: self.pvlan_family(name) for name in removals}
        known = {name for name, serial in self.have_attach_state}
        unread = {other for members in family.values() for other in members if other not in known and other in self.pvlan_index}
        if unread:
            self.have_attach_state.update(self.pvlan_row_states(unread))
        for name, serials in list(removals.items()):
            for other in family[name] - {name}:
                if other in no_deploy:
                    continue
                for serial in serials:
                    if self.pvlan_saved_removal(self.have_attach_state.get((other, serial))):
                        removals.setdefault(other, set()).add(serial)
        self.pvlan_removals = removals

    def pvlan_report_deploy_plan(self):
        """Report the planned removal deploys and the undeploy switches of removed PVLAN networks."""
        if not getattr(self, "pvlan_request", False):
            return
        plan = set()
        for name, serials in self.pvlan_removals.items():
            plan |= {(name, serial) for serial in serials}
        for name in self.diff_delete or {}:
            if self.pvlan_kind(name):
                plan |= {key for key, state in self.have_attach_state.items() if key[0] == name and (state[0] or self.pvlan_saved_removal(state))}
        if plan:
            self.result["pvlan_deploy_plan"] = [
                {"net_name": name, "switch": self.pvlan_switch_label(serial), "lanAttachState": (self.have_attach_state.get((name, serial)) or (None, "NA"))[1]}
                for name, serial in sorted(plan)
            ]

    def pvlan_undeploy_keys(self, payload):
        """
        Return the (networkName, serial) pairs to undeploy before a delete.

        Regular networks keep the inherited switches. A PVLAN network to delete
        is undeployed only where its row is attached or holds a saved removal:
        the inherited map has only the attached rows, or every switch of the
        attachment list when every row is PENDING.
        """
        keys = set()
        for name in payload["networkNames"].split(","):
            if not self.pvlan_kind(name):
                keys |= {(name, serial) for serial in self.network_sn_detach_map.get(name, set())}
        for name in self.diff_delete:
            if self.pvlan_kind(name):
                keys |= {
                    key for key, state in self.have_attach_state.items()
                    if key[0] == name and (state[0] or self.pvlan_saved_removal(state))
                }
        return keys

    def pvlan_close_family(self, mapping):
        """
        Add to a per-switch network deploy the members of the same PVLAN family
        that hold saved work on that switch, such as a primary that NDFC added
        or withdrew with its secondaries. A network deploy changes only the
        networks it names.
        """
        names = set()
        for networks in mapping.values():
            for name in networks:
                if self.pvlan_kind(name):
                    names |= self.pvlan_family(name)
        if not names:
            return mapping
        names = {name for name in names if name in self.pvlan_eff or name in self.pvlan_index}
        states = self.pvlan_row_states(names)
        no_deploy = self.get_no_deploy_net_names()
        closed = {}
        for serial, networks in mapping.items():
            closed[serial] = list(networks)
            for name in networks:
                if not self.pvlan_kind(name):
                    continue
                for other in sorted(self.pvlan_family(name)):
                    if other not in closed[serial] and other not in no_deploy and self.pvlan_row_pending(states.get((other, serial))):
                        closed[serial].append(other)
        return closed

    def pvlan_deploy(self, keys):
        """
        # Summary

        Deploy (networkName, serial) pairs of a PVLAN request and nothing else.

        switch mode: one config-deploy of these switches, which also pushes
        any other saved work on them. resource mode: one network deploy that
        names these networks per switch, closed over their PVLAN family.
        """
        if not keys:
            return
        if self.deploy_mode == "switch":
            serials = sorted({serial for name, serial in keys})
            path = self.paths["GET_NET_SWITCH_CONFIG_DEPLOY"].format(self.fabric, ",".join(serials))
            resp = dcnm_send(self.module, "POST", path)
            self.pvlan_deployed |= set(keys)
        else:
            mapping = {}
            for name, serial in sorted(keys):
                mapping.setdefault(serial, []).append(name)
            mapping = self.pvlan_close_family(mapping)
            path = self.paths["GET_NET"].format(self.fabric).replace(f"/fabrics/{self.fabric}/networks", "/networks/deploy")
            resp = dcnm_send(self.module, "POST", path, json.dumps({serial: ",".join(names) for serial, names in mapping.items()}))
            self.pvlan_deployed |= {(name, serial) for serial, names in mapping.items() for name in names}
        self.result["response"].append(resp)
        fail, self.result["changed"] = self.handle_response(resp, "deploy")
        if fail:
            self.failure(resp)

    def pvlan_removal_settled(self, name, rows, detach, deploy):
        """
        Return True when every row of a PVLAN network being deleted is NA.

        A row still attached is queued once for an ordered detach; a saved
        removal is queued once for a deploy of that row. OUT-OF-SYNC and
        FAILED are not terminal: after a config-preview they still hold the
        configuration on the switch.
        """
        settled = True
        for row in rows:
            key = (name, row.get("switchSerialNo"))
            state = (bool(row.get("isLanAttached")), row.get("lanAttachState"))
            if state[0]:
                settled = False
                if key not in self.pvlan_redetached:
                    detach.append(key)
            elif self.pvlan_saved_removal(state):
                settled = False
                if key not in self.pvlan_deployed:
                    deploy.add(key)
            elif str(state[1] or "").upper() not in ("NA", ""):
                settled = False
        return settled

    def pvlan_settle_removals(self, detach, deploy):
        """Send the queued detaches through the ordered PVLAN path, then deploy the queued rows."""
        if detach:
            self.pvlan_redetached |= set(detach)
            # The detach saves a new removal that the earlier deploy did not push.
            self.pvlan_deployed -= set(detach)
            entries = []
            for name in dict.fromkeys(name for name, serial in detach):
                items = [{"serialNumber": serial, "networkName": name, "fabric": self.fabric, "deployment": False} for other, serial in detach if other == name]
                entries.append({"networkName": name, "lanAttachList": items})
            self.pvlan_push_attachments(entries, detach_step=True)
        self.pvlan_deploy(deploy)

    def pvlan_create_payload(self, net):
        """Return the create body for a PVLAN network."""
        net_type = self.pvlan_type_of(net)
        want_conf = json.loads(net["networkTemplateConfig"])
        if net_type == "Primary":
            body = copy.deepcopy(net)
            template_conf = self.build_create_template_config(want_conf, want_conf.get("vlanId", ""), set())
            template_conf["type"] = net_type
            body.update({"networkTemplateConfig": json.dumps(template_conf), "type": net_type, "primaryNetworkId": -1})
            return body

        template_conf = {
            "networkName": net["networkName"],
            "vlanId": want_conf.get("vlanId", ""),
            "vlanName": want_conf.get("vlanName", ""),
            "type": net_type,
            "primaryNetworkName": "",
            "segmentId": net["networkId"],
            "rtBothAuto": want_conf.get("rtBothAuto", False),
            "isLayer2Only": True,
            "networkMode": "layer2",
            "vrfName": "NA",
        }
        for key in ("mcastGroup", "xconnect"):
            if key in want_conf:
                template_conf[key] = want_conf[key]
        return {
            "fabric": net["fabric"],
            "networkName": net["networkName"],
            "displayName": net.get("displayName", net["networkName"]),
            "networkId": net["networkId"],
            "networkTemplate": self.PVLAN_SECONDARY_TEMPLATE,
            "networkExtensionTemplate": self.PVLAN_SECONDARY_TEMPLATE,
            "vrf": "NA",
            "type": net_type,
            "primaryNetworkId": net["primaryNetworkId"],
            "networkTemplateConfig": json.dumps(template_conf),
        }

    def pvlan_update_payload(self, net):
        """
        Return the update body for a PVLAN network.

        NDFC replaces the stored template config with the one in a PUT, so the
        body starts from the stored config and overlays the managed keys.
        """
        net_type = self.pvlan_type_of(net)
        raw = getattr(self, "pvlan_have_raw", {}).get(net["networkName"]) or {}
        stored = raw.get("networkTemplateConfig") or {}
        if isinstance(stored, str):
            stored = json.loads(stored) if stored else {}
        want_conf = json.loads(net["networkTemplateConfig"])
        template_conf = dict(stored)
        if net_type == "Primary":
            # Merged state removes the per-server DHCP keys in favor of dhcpServers.
            for key in ("dhcpServerAddr1", "dhcpServerAddr2", "dhcpServerAddr3", "vrfDhcp", "vrfDhcp2", "vrfDhcp3"):
                if key not in want_conf:
                    template_conf.pop(key, None)
            template_conf.update(want_conf)
        else:
            for key in ("vlanId", "vlanName", "networkName", "rtBothAuto", "mcastGroup", "xconnect"):
                if key in want_conf:
                    template_conf[key] = want_conf[key]
        template_conf["type"] = net_type
        return {
            "fabric": net["fabric"],
            "networkName": net["networkName"],
            "displayName": net.get("displayName", net["networkName"]),
            "networkId": net["networkId"],
            "networkTemplate": net["networkTemplate"],
            "networkExtensionTemplate": net["networkExtensionTemplate"],
            "vrf": net["vrf"],
            "type": net_type,
            "primaryNetworkId": net["primaryNetworkId"],
            "networkTemplateConfig": json.dumps(template_conf),
        }

    def pvlan_push_networks(self, nets, method):
        """Create (POST) or update (PUT) PVLAN networks one at a time, primaries first."""
        base_path = self.paths["GET_NET"].format(self.fabric)
        for net in sorted(nets, key=lambda net: self.pvlan_type_of(net) != "Primary"):
            if method == "POST":
                path = base_path
                body = self.pvlan_create_payload(net)
            else:
                path = base_path + "/" + net["networkName"]
                body = self.pvlan_update_payload(net)
            resp = dcnm_send(self.module, method, path, json.dumps(body))
            self.result["response"].append(resp)
            fail, self.result["changed"] = self.handle_response(resp, "create")
            if fail:
                self.failure(resp)

    def pvlan_delete_networks(self, names):
        """Delete PVLAN networks one at a time, secondaries before primaries."""
        base_path = self.paths["GET_NET"].format(self.fabric)
        for name in sorted(names, key=lambda name: self.pvlan_kind(name) == "Primary"):
            resp = dcnm_send(self.module, "DELETE", base_path + "/" + name)
            self.result["response"].append(resp)
            fail, self.result["changed"] = self.handle_response(resp, "delete")
            if fail:
                self.failure(resp)

    def pvlan_read_state(self):
        """
        Read the networks touched by a failed PVLAN request, regular ones
        included, and their attachments.

        Only a successful read with a list body sets a section. When a read
        fails, that section and the ones after it stay None (unknown) and
        read_error says why; a network is reported absent only from a
        successful network list read.
        """
        names = set(getattr(self, "pvlan_eff", {})) | set(getattr(self, "pvlan_delete_names", set()))
        names |= {net["networkName"] for net in self.want_create} | set(self.diff_delete)
        names = sorted(names)
        state = {"networks": None, "attachments": None}

        def read(path):
            resp = dcnm_send(self.module, "GET", path)
            if not isinstance(resp, dict) or resp.get("RETURN_CODE") != 200 or not isinstance(resp.get("DATA"), list):
                code = resp.get("RETURN_CODE") if isinstance(resp, dict) else None
                raise ValueError("read of {0} failed, RETURN_CODE {1}".format(path, code))
            return resp["DATA"]

        try:
            found = {}
            for net in read(self.paths["GET_NET"].format(self.fabric)):
                found[net["networkName"]] = net
            networks = {}
            for name in names:
                net = found.get(name)
                networks[name] = "absent" if net is None else {
                    key: net.get(key) for key in ("networkId", "type", "primaryNetworkId", "networkStatus")
                }
            state["networks"] = networks
            present = [name for name in names if name in found]
            attachments = {}
            if present:
                for entry in read(self.paths["GET_NET_ATTACH"].format(self.fabric, ",".join(present))):
                    for row in entry.get("lanAttachList") or []:
                        if not row.get("isLanAttached") and row.get("lanAttachState") in (None, "", "NA"):
                            continue
                        attachments.setdefault(entry["networkName"], []).append(
                            {key: row.get(key) for key in ("switchSerialNo", "isLanAttached", "lanAttachState", "portNames")}
                        )
            state["attachments"] = attachments
        except Exception as exc:  # pylint: disable=broad-except
            state["read_error"] = str(exc)
        return state

    @staticmethod
    def pvlan_write_op(resp):
        """Return the operation name handle_response() takes for a write response, from its method and path."""
        path = str(resp.get("REQUEST_PATH", ""))
        if path.endswith("/attachments"):
            return "attach"
        if "/config-deploy/" in path or path.endswith("/deploy") or path.endswith("/deployments"):
            return "deploy"
        if str(resp.get("METHOD")).upper() == "DELETE":
            return "delete"
        return "create"

    def pvlan_changed(self):
        """
        Return True when a write answered earlier in this run changed the
        configuration, whatever the last response said.

        self.result["changed"] holds the value of the latest response only, and
        a failed run keeps its earlier writes. The value is therefore derived
        from every write response of the run. A response counts when the module
        judged it not failed and handle_response() reports a change: an
        accepted deploy counts as the success path counts it (a request the
        controller accepted, not proof that a switch converged), unless the
        controller found nothing pending. An attachment POST with per-item
        results counts when at least one item reported success, even if other
        items were refused. A response the module judged failed does not count:
        it may or may not have changed anything, and
        pvlan_acknowledged_writes() lists it as failed. The one non-2xx response
        that counts is the regular bulk delete answered with 500 and a nonempty
        successList, which bulk_delete_networks_with_retry() already treats as
        a partial deletion. Reads, previews and the bulk capability probe are
        not responses of the run.
        """
        for resp in self.result.get("response") or []:
            if not isinstance(resp, dict) or str(resp.get("METHOD", "")).upper() not in ("POST", "PUT", "DELETE"):
                continue
            code = resp.get("RETURN_CODE")
            if (
                code == 500
                and str(resp.get("METHOD", "")).upper() == "DELETE"
                and "/bulk-delete/networks" in str(resp.get("REQUEST_PATH", ""))
                and isinstance(resp.get("DATA"), dict)
                and resp["DATA"].get("successList")
            ):
                # bulk_delete_networks_with_retry() reads this 500 as a partial
                # deletion and records a change for the listed networks.
                return True
            if not isinstance(code, int) or not 200 <= code < 300:
                continue
            op = self.pvlan_write_op(resp)
            data = resp.get("DATA")
            if op == "attach" and isinstance(data, dict) and data and not resp.get("ERROR") and resp.get("MESSAGE") in ("OK", "Multi-Status"):
                if len(data) > len(self.pvlan_failed_items(resp)):
                    return True
                continue
            judged_failed, judged_changed = self.handle_response(resp, op)
            if not judged_failed and judged_changed:
                return True
        return False

    def pvlan_acknowledged_writes(self):
        """
        Return the writes the controller answered with 2xx before a failure, in
        order. An acknowledgement is not proof of the resulting state.

        outcome is "acknowledged" when the module found no error in the
        response, "items_refused" when an attachment POST refused items (listed
        in refused_items), and "failed" when handle_response() judged the
        response a failure for another reason, for example an ERROR key, a
        MESSAGE other than OK or an error text in a string DATA; error keeps
        that text. A failed write may or may not have changed anything.
        """
        writes = []
        for resp in self.result.get("response") or []:
            if not isinstance(resp, dict) or str(resp.get("METHOD", "")).upper() not in ("POST", "PUT", "DELETE"):
                continue
            code = resp.get("RETURN_CODE")
            if not isinstance(code, int) or not 200 <= code < 300:
                continue
            op = self.pvlan_write_op(resp)
            judged_failed = self.handle_response(resp, op)[0]
            write = {"method": resp.get("METHOD"), "path": resp.get("REQUEST_PATH"), "return_code": code, "outcome": "acknowledged"}
            failed = self.pvlan_failed_items(resp) if op == "attach" else []
            if failed:
                write.update({"outcome": "items_refused", "refused_items": failed})
            if resp.get("ERROR") or resp.get("MESSAGE") not in ("OK", "Multi-Status") or (judged_failed and not failed):
                data = resp.get("DATA")
                error = resp.get("ERROR") or (data if isinstance(data, str) and judged_failed else None) or resp.get("MESSAGE")
                write.update({"outcome": "failed", "error": error})
            writes.append(write)
        return writes


def main():
    """main entry point for module execution"""

    # Logging setup
    try:
        log = Log()
        log.commit()
    except (TypeError, ValueError):
        pass

    element_spec = dict(
        fabric=dict(required=True, type="str"),
        patch_version=dict(required=False, type="str"),
        _fabric_details=dict(
            required=False,
            type="dict",
            options=dict(
                fabric_type=dict(
                    required=True,
                    type="str",
                    choices=["multicluster_parent", "multicluster_child", "multisite_parent", "multisite_child", "standalone"]
                ),
                cluster_name=dict(required=False, type="str", default=""),
                nd_version=dict(required=False, type="float"),
                ndfc_version=dict(required=False, type="str")
            )
        ),
        config=dict(required=False, type="list", elements="dict"),
        state=dict(
            default="merged",
            choices=["merged", "replaced", "deleted", "overridden", "query"],
        ),
        deploy_mode=dict(
            required=False,
            type="str",
            choices=["switch", "resource"],
            default="switch"
        ),
    )

    module = AnsibleModule(argument_spec=element_spec, supports_check_mode=True)

    dcnm_net = DcnmNetwork(module)

    if not dcnm_net.ip_sn:
        module.fail_json(msg="Fabric {0} missing on ND or does not have any switches".format(dcnm_net.fabric))

    dcnm_net.validate_input()

    dcnm_net.get_want()
    dcnm_net.get_have()

    warn_msg = None

    # self.want would have defaulted all optional objects not included in playbook. But the way
    # these objects are handled is different between 'merged' and 'replaced' states. For 'merged'
    # state, objects not included in the playbook must be left as they are and for state 'replaced'
    # they must be purged or defaulted.
    dcnm_net.update_want()
    dcnm_net.finalize_secondary_gws_compat()

    # Every PVLAN check runs here, before get_diff_merge() can send its
    # automatic-ID POST.
    dcnm_net.pvlan_prepare()

    if module.params["state"] == "merged":
        warn_msg = dcnm_net.get_diff_merge()

    if module.params["state"] == "replaced":
        warn_msg = dcnm_net.get_diff_replace()

    if module.params["state"] == "overridden":
        warn_msg = dcnm_net.get_diff_override()

    if module.params["state"] in ("replaced", "overridden"):
        dcnm_net.pvlan_plan_pins()

    if module.params["state"] in ("merged", "replaced", "overridden"):
        dcnm_net.pvlan_plan_removal_deploys()

    if module.params["state"] == "deleted":
        dcnm_net.get_diff_delete()

    if module.params["state"] == "query":
        dcnm_net.get_diff_query()
        dcnm_net.result["response"] = dcnm_net.query

    if module.params["state"] in ("replaced", "overridden", "deleted"):
        dcnm_net.pvlan_check_port_detach_peers()

    dcnm_net.pvlan_report_deploy_plan()
    dcnm_net.result["warnings"].append(warn_msg) if warn_msg else []

    if (
        dcnm_net.diff_create
        or dcnm_net.diff_create_quick
        or dcnm_net.diff_attach
        or dcnm_net.diff_deploy
        or dcnm_net.diff_delete
        or dcnm_net.diff_create_update
        or dcnm_net.diff_detach
        or dcnm_net.diff_undeploy
        or dcnm_net.pvlan_removals
    ):
        dcnm_net.result["changed"] = True
    else:
        module.exit_json(**dcnm_net.result)

    dcnm_net.format_diff()
    dcnm_net.result["diff"] = dcnm_net.diff_input_format

    if module.check_mode:
        module.exit_json(**dcnm_net.result)

    dcnm_net.push_to_remote()
    dcnm_net.result["deploy_payload"] = dcnm_net.deploy_payload

    module.exit_json(**dcnm_net.result)


if __name__ == "__main__":
    main()
