"""Decimal interface speeds reach controller payloads without changing legacy spelling."""

from __future__ import absolute_import, division, print_function

__metaclass__ = type

import pytest

from ansible_collections.cisco.dcnm.plugins.modules.dcnm_interface import DcnmIntf

from .helpers.binding_harness import (
    ACCESS,
    TRUNK,
    _collect_policies,
    base_for,
    cfg_for,
    run_configs,
    writes,
)


@pytest.mark.parametrize("parent", [ACCESS, TRUNK])
@pytest.mark.parametrize("speed", ["2.5Gb", "2.5gb", "2.5GB"])
def test_decimal_speed_reaches_interface_payload(parent, speed):
    config = cfg_for(parent, base_for(parent, speed=speed), deploy=False)
    result, calls = run_configs([config], "merged", deploy=False)
    assert result.get("failed") is not True, result.get("msg")
    policies = []
    _collect_policies([call["payload"] for call in writes(calls)], policies)
    assert policies, "the real module must emit an interface policy"
    assert all(policy["interfaces"][0]["nvPairs"]["SPEED"] == "2.5Gb" for policy in policies)


@pytest.mark.parametrize("speed,expected", [("1Gb", "1Gb"), ("100GB", "100Gb"), ("10mb", "10Mb"), ("auto", "Auto"), ("", "")])
def test_speed_translation_preserves_existing_values(speed, expected):
    interface = object.__new__(DcnmIntf)
    assert interface.dcnm_intf_xlate_speed(speed) == expected
