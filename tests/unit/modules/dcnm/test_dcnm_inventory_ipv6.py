# Copyright (c) 2026 Cisco and/or its affiliates.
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

"""Unit tests for IPv6 seed IP matching in dcnm_inventory (switch discovery)."""

from __future__ import absolute_import, division, print_function

__metaclass__ = type

import copy
from unittest.mock import Mock, patch

from ansible_collections.cisco.dcnm.plugins.modules import dcnm_inventory
from ansible_collections.cisco.dcnm.plugins.modules.dcnm_inventory import DcnmInventory


def _instance():
    """DcnmInventory without running __init__ (no controller access)."""
    obj = DcnmInventory.__new__(DcnmInventory)
    obj.module = Mock()
    obj.fabric = "fabric1"
    obj.nd = False
    obj.result = {"changed": False, "response": []}
    obj.handle_response = Mock(return_value=(False, False))
    return obj


def _discover(seed_ip, controller_data):
    obj = _instance()
    response = {"RETURN_CODE": 200, "DATA": controller_data}
    with patch.object(dcnm_inventory, "dcnm_send", return_value=response):
        return obj.update_discover_params({"seedIP": seed_ip}), response


def test_discover_matches_equivalent_ipv6_notation():
    """An expanded seed IP matches the compressed address returned by the controller."""
    controller_data = [{"ipaddr": "2001:db8:7::161", "serialNumber": "SERIAL1"}]
    switch = _discover("2001:db8:7:0:0:0:0:161", controller_data)[0]
    assert [sw["serialNumber"] for sw in switch] == ["SERIAL1"]
    assert switch[0]["ipaddr"] == "2001:db8:7::161"


def test_discover_canonicalizes_controller_address_without_changing_response():
    controller_data = [{"ipaddr": "2001:0DB8:0007:0000:0000:0000:0000:0161", "serialNumber": "SERIAL1"}]
    original = copy.deepcopy(controller_data)
    switch, response = _discover("2001:db8:7::161", controller_data)
    assert switch[0]["ipaddr"] == "2001:db8:7::161"
    assert response["DATA"] == original


def test_discover_ipv4_unchanged():
    switch = _discover("10.1.1.1", [{"ipaddr": "10.1.1.1", "serialNumber": "SERIAL1"}])[0]
    assert switch[0]["ipaddr"] == "10.1.1.1"


def test_discover_returns_empty_list_when_no_match():
    switch = _discover("2001:db8:7::162", [{"ipaddr": "2001:db8:7::161", "serialNumber": "SERIAL1"}])[0]
    assert switch == []


def test_discover_returns_empty_list_without_data():
    obj = _instance()
    with patch.object(dcnm_inventory, "dcnm_send", return_value={"RETURN_CODE": 200}):
        assert obj.update_discover_params({"seedIP": "2001:db8:7::161"}) == []
