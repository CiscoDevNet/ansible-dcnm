"""Exercise loopback speed defaults in the public diff and the outgoing request."""

from __future__ import absolute_import, division, print_function

__metaclass__ = type

import pytest

from .helpers import binding_harness as h


@pytest.mark.parametrize("state", ["merged", "replaced"])
@pytest.mark.parametrize("mode, speed, expected", [
    ("fabric", None, None),
    ("fabric", "auto", "Auto"),
    ("lo", None, "Auto"),
])
def test_loopback_speed(state, mode, speed, expected):
    profile = {"mode": mode, "ipv4_addr": "192.0.2.131"}
    if speed is not None:
        profile["speed"] = speed
    result, calls = h.run(profile, state, parent=h.LOOPBACK)

    for payload in (h.request_nvpairs(calls), h.diff_nvpairs(result)):
        assert len(payload) == 1
        assert payload[0]["IP"] == profile["ipv4_addr"]
        if expected is None:
            assert "SPEED" not in payload[0]
        else:
            assert payload[0]["SPEED"] == expected
