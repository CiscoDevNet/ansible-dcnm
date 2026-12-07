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

"""Reachability checks must follow the connection's proxy selection."""

from __future__ import absolute_import, division, print_function

__metaclass__ = type

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import Mock

import pytest
import requests
from ansible.module_utils.connection import ConnectionError
from ansible_collections.cisco.dcnm.plugins.httpapi.dcnm import HttpApi


@pytest.fixture(autouse=True)
def isolated_proxy_environment(monkeypatch):
    """Keep tests independent of runner proxies and real user netrc files."""
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.lower(), raising=False)
    monkeypatch.delenv("REQUEST_METHOD", raising=False)
    monkeypatch.setattr(requests.sessions, "get_netrc_auth", Mock(return_value=None))


@pytest.fixture
def recorded_sessions(monkeypatch):
    sessions = []
    original_session = requests.sessions.Session

    class RecordedSession(original_session):
        def __init__(self):
            super(RecordedSession, self).__init__()
            self.was_closed = False
            sessions.append(self)

        def close(self):
            self.was_closed = True
            super(RecordedSession, self).close()

    monkeypatch.setattr(requests.sessions, "Session", RecordedSession)
    return sessions


@pytest.fixture
def origin_and_proxy():
    hits = {"origin": 0, "proxy": 0}

    def handler(label):
        class Handler(BaseHTTPRequestHandler):
            def do_HEAD(self):
                hits[label] += 1
                self.send_response(204)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, format_string, *args):
                pass

        return Handler

    servers = [ThreadingHTTPServer(("127.0.0.1", 0), handler(label)) for label in ("origin", "proxy")]
    threads = [threading.Thread(target=server.serve_forever, daemon=True) for server in servers]
    for thread in threads:
        thread.start()
    try:
        yield hits, ["http://127.0.0.1:{0}".format(server.server_port) for server in servers]
    finally:
        for server in servers:
            server.shutdown()
            server.server_close()
        for thread in threads:
            thread.join(timeout=2)
            assert not thread.is_alive()


def api_for(mock_connection, url, use_proxy):
    mock_connection._url = url
    mock_connection.get_option.return_value = use_proxy
    http_api = HttpApi(mock_connection)
    http_api.connection = mock_connection
    return http_api


@pytest.mark.parametrize("variable", ["HTTP_PROXY", "ALL_PROXY"])
@pytest.mark.parametrize(
    "use_proxy,no_proxy,expected",
    [(False, "", "origin"), (True, "", "proxy"), (True, "127.0.0.1", "origin")],
)
def test_reachability_uses_selected_local_endpoint(
    variable, use_proxy, no_proxy, expected, monkeypatch, mock_connection, origin_and_proxy, recorded_sessions
):
    hits, urls = origin_and_proxy
    origin_url, proxy_url = urls
    monkeypatch.setenv(variable, proxy_url)
    monkeypatch.setenv("NO_PROXY", no_proxy)

    api_for(mock_connection, origin_url, use_proxy).check_url_connection()

    assert hits[expected] == 1
    assert sum(hits.values()) == 1
    assert len(recorded_sessions) == 1
    assert recorded_sessions[0].was_closed


@pytest.mark.parametrize("variable,scheme", [("HTTP_PROXY", "http"), ("HTTPS_PROXY", "https"), ("ALL_PROXY", "https")])
@pytest.mark.parametrize("use_proxy", [False, True, None])
def test_proxy_environment_is_merged_before_transport(
    variable, scheme, use_proxy, monkeypatch, mock_connection, recorded_sessions
):
    """Exercise real Requests environment merging without a TLS server or external network."""
    proxy_url = "http://proxy.example:8080"
    url = "{0}://controller.example".format(scheme)
    monkeypatch.setenv(variable, proxy_url)
    observed = []

    def send(session, request, **kwargs):
        observed.append(requests.utils.select_proxy(request.url, kwargs["proxies"]) or None)
        assert request.method == "HEAD"
        assert kwargs["verify"] is False
        assert session.trust_env is True
        response = requests.Response()
        response.status_code = 204
        return response

    monkeypatch.setattr(requests.sessions.Session, "send", send)
    api_for(mock_connection, url, use_proxy).check_url_connection()

    assert observed == [None if use_proxy is False else proxy_url]
    assert recorded_sessions[0].was_closed


def test_reachability_keeps_netrc_behavior_when_proxy_disabled(monkeypatch, mock_connection, recorded_sessions):
    netrc = Mock(return_value=("fixture-user", "fixture-password"))
    monkeypatch.setattr(requests.sessions, "get_netrc_auth", netrc)
    response = requests.Response()
    response.status_code = 204
    monkeypatch.setattr(requests.sessions.Session, "send", Mock(return_value=response))

    api_for(mock_connection, "https://controller.example", False).check_url_connection()

    netrc.assert_called_once_with("https://controller.example")
    assert recorded_sessions[0].trust_env is True
    assert recorded_sessions[0].was_closed


def test_reachability_translates_failures_and_closes_session(monkeypatch, mock_connection, recorded_sessions):
    monkeypatch.setattr(
        requests.sessions.Session, "send", Mock(side_effect=requests.exceptions.RequestException("fixture connection failure"))
    )

    with pytest.raises(ConnectionError) as error:
        api_for(mock_connection, "https://controller.example", False).check_url_connection()

    assert "fixture connection failure" in str(error.value)
    assert "Please verify that the DCNM controller HTTPS URL" in str(error.value)
    assert recorded_sessions[0].was_closed
