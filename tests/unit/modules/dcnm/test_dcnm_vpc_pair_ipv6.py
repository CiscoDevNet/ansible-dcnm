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

"""Unit tests for IPv6 peer handling in dcnm_vpc_pair (peer validation and canonical lookup)."""

from __future__ import absolute_import, division, print_function

__metaclass__ = type

from unittest.mock import Mock

import pytest

from ansible_collections.cisco.dcnm.plugins.modules import dcnm_vpc_pair
from .fixtures.dcnm_vpc_pair.dcnm_vpc_pair_common import dcnm_vpc_pair_fixture  # noqa: F401  pylint: disable=unused-import
from ansible_collections.cisco.dcnm.plugins.modules.dcnm_vpc_pair import (
    DcnmVpcPair,
    dcnm_canonical_ip,
    dcnm_vpc_pair_invalid_ip_params,
)


class _Fail(Exception):
    pass


def _instance(ip_sn=None, hn_sn=None):
    """DcnmVpcPair without running __init__ (no controller access)."""
    obj = DcnmVpcPair.__new__(DcnmVpcPair)
    obj.module = Mock()
    obj.module.fail_json = Mock(side_effect=lambda **kw: (_ for _ in ()).throw(_Fail(kw.get("msg"))))
    obj.vpc_pair_info = []
    obj.ip_sn = ip_sn or {}
    obj.hn_sn = hn_sn or {}
    return obj


@pytest.mark.parametrize(
    "value, expected",
    [
        ("2001:db8:7:0:0:0:0:162", "2001:db8:7::162"),
        ("2001:0DB8:0007:0000:0000:0000:0000:0163", "2001:db8:7::163"),
        ("2001:db8:7::162", "2001:db8:7::162"),
        ("10.1.1.1", "10.1.1.1"),
        ("leaf1", "leaf1"),
        ("SERIAL12345", "SERIAL12345"),
        (None, None),
        (5, 5),
    ],
)
def test_canonical_ip(value, expected):
    assert dcnm_canonical_ip(value) == expected


def test_invalid_ip_params_accepts_ipv4_and_ipv6():
    assert dcnm_vpc_pair_invalid_ip_params({"peerOneId": "10.1.1.1", "peerTwoId": "2001:db8:7::163"}) == []
    assert dcnm_vpc_pair_invalid_ip_params({}) == []  # optional peers (query)


def test_invalid_ip_params_rejects_garbage():
    out = dcnm_vpc_pair_invalid_ip_params({"peerOneId": "2001:db8:::1", "peerTwoId": "10.1.1.300"})
    assert out == ["2001:db8:::1 : Invalid IPv6 address syntax", "10.1.1.300 : Invalid IPv4 address syntax"]


def test_validate_deleted_and_query_accept_ipv6():
    for method in ("dcnm_vpc_pair_validate_deleted_state_input", "dcnm_vpc_pair_validate_query_state_input"):
        obj = _instance()
        getattr(obj, method)([{"peerOneId": "2001:db8:7::162", "peerTwoId": "2001:db8:7::163"}])
        assert obj.vpc_pair_info == [{"peerOneId": "2001:db8:7::162", "peerTwoId": "2001:db8:7::163"}]


def test_validate_deleted_rejects_invalid_ip():
    obj = _instance()
    with pytest.raises(_Fail) as exc:
        obj.dcnm_vpc_pair_validate_deleted_state_input([{"peerOneId": "2001:db8:::1", "peerTwoId": "2001:db8:7::163"}])
    assert "Invalid IPv6 address syntax" in str(exc.value)


def test_translate_matches_equivalent_ipv6_notation():
    """Expanded playbook IPs resolve against the compressed inventory key (former 'not a valid one' failure)."""
    ip_sn = {"2001:db8:7::162": "SN162", "2001:db8:7::163": "SN163"}
    obj = _instance(ip_sn=ip_sn)
    cfg = [{"peerOneId": "2001:db8:7:0:0:0:0:162", "peerTwoId": "2001:DB8:7::163"}]
    obj.dcnm_vpc_pair_translate_playbook_info(cfg, ip_sn, {})
    assert cfg == [{"peerOneId": "2001:db8:7::162", "peerTwoId": "2001:db8:7::163"}]


def test_translate_keeps_ipv4():
    ip_sn = {"10.1.1.1": "SN1", "10.1.1.2": "SN2"}
    obj = _instance(ip_sn=ip_sn)
    cfg = [{"peerOneId": "10.1.1.1", "peerTwoId": "10.1.1.2"}]
    obj.dcnm_vpc_pair_translate_playbook_info(cfg, ip_sn, {})
    assert cfg == [{"peerOneId": "10.1.1.1", "peerTwoId": "10.1.1.2"}]


def test_validate_input_accepts_ipv6_peers(dcnm_vpc_pair_fixture):  # noqa: F811
    """create/replace path: IPv6 peers used to fail with 'Invalid IPv4 address syntax'."""
    vpc_pair = dcnm_vpc_pair_fixture
    vpc_pair.src_fabric_info = {"fabricTechnology": "VXLAN"}
    vpc_pair.dcnm_version = 12
    cfg = {"peerOneId": "2001:db8:7::162", "peerTwoId": "2001:db8:7::163", "useVirtualPeerlink": True}
    vpc_pair.dcnm_vpc_pair_validate_input([cfg])
    assert len(vpc_pair.vpc_pair_info) == 1
    assert vpc_pair.vpc_pair_info[0]["peerOneId"] == "2001:db8:7::162"
    assert vpc_pair.vpc_pair_info[0]["peerTwoId"] == "2001:db8:7::163"


def test_module_symbols_exported():
    assert dcnm_vpc_pair.dcnm_canonical_ip is dcnm_canonical_ip


# ---- shared helper dcnm_get_ip_addr_info: equivalent IPv6 notation resolves to the ip_sn key ----

from ansible_collections.cisco.dcnm.plugins.module_utils.network.dcnm import dcnm as dcnm_utils  # noqa: E402


def _fail_module():
    module = Mock()
    module.fail_json = Mock(side_effect=lambda **kw: (_ for _ in ()).throw(_Fail(kw.get("msg"))))
    return module


@pytest.mark.parametrize(
    "given",
    ["2001:db8:7::161", "2001:db8:7:0:0:0:0:161", "2001:0DB8:0007:0000:0000:0000:0000:0161"],
)
def test_get_ip_addr_info_equivalent_ipv6(given):
    ip_sn = {"2001:db8:7::161": "SN161"}
    # always returns the key as stored in ip_sn, so ip_sn[result] keeps working
    assert dcnm_utils.dcnm_get_ip_addr_info(_fail_module(), given, ip_sn, {}) == "2001:db8:7::161"


def test_get_ip_addr_info_expanded_key_compressed_given():
    ip_sn = {"2001:db8:7:0:0:0:0:161": "SN161"}
    assert dcnm_utils.dcnm_get_ip_addr_info(_fail_module(), "2001:db8:7::161", ip_sn, {}) == "2001:db8:7:0:0:0:0:161"


def test_get_ip_addr_info_returns_stored_key_both_directions():
    """The lookup returns the key as stored in ip_sn, never the canonical spelling."""
    ip_sn = {"2001:db8:7:0:0:0:0:161": "serial"}
    result = dcnm_utils.dcnm_get_ip_addr_info(_fail_module(), "2001:db8:7::161", ip_sn, {})
    assert result == "2001:db8:7:0:0:0:0:161"
    assert ip_sn[result] == "serial"

    ip_sn = {"2001:db8:7::161": "serial"}
    result = dcnm_utils.dcnm_get_ip_addr_info(_fail_module(), "2001:db8:7:0:0:0:0:161", ip_sn, {})
    assert result == "2001:db8:7::161"
    assert ip_sn[result] == "serial"


def test_get_ip_addr_info_unknown_ip_still_fails():
    with pytest.raises(_Fail):
        dcnm_utils.dcnm_get_ip_addr_info(_fail_module(), "2001:db8:7::999", {"2001:db8:7::161": "SN"}, {})


def test_get_ip_addr_info_ipv4_unchanged():
    ip_sn = {"10.1.1.1": "SN1"}
    assert dcnm_utils.dcnm_get_ip_addr_info(_fail_module(), "10.1.1.1", ip_sn, {}) == "10.1.1.1"
    with pytest.raises(_Fail):
        dcnm_utils.dcnm_get_ip_addr_info(_fail_module(), "10.1.1.2", ip_sn, {})
