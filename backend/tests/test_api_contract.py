"""Frontend/backend contract: every call the SPA makes (src/services/api.js) is an operation this backend serves.

Uses the same reader as scripts/security/openapi_diff.py, which CI also runs with --strict, and its --live
classification against this app in-process, so the check that guards production is itself tested here.
"""

import http.client
import importlib.util
from pathlib import Path

import pytest

from app.main import app

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "security" / "openapi_diff.py"
_spec = importlib.util.spec_from_file_location("openapi_diff", _SCRIPT)
openapi_diff = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(openapi_diff)


def _in_process(client):
    """The --live probe's request (no token, empty JSON body for writes), sent to this app instead of a URL."""

    def send(_base, method, path):
        body = {} if method in ("POST", "PUT", "PATCH") else None
        response = client.request(method, "/api" + path.replace("*", openapi_diff.PROBE_ID), json=body)
        return response.status_code, response.text

    return send


class TestFrontendContract:
    def test_every_frontend_call_is_served(self):
        """TC-API-CON-001 | - | - | positive | every METHOD + path that api.js sends is an operation of this backend"""
        broken = openapi_diff.frontend_calls() - openapi_diff.offered_ops(app.openapi())

        assert broken == set()

    def test_reader_sees_multi_line_and_method_specific_calls(self):
        """TC-API-CON-002 | - | - | positive | the reader takes the method from each call, including calls written over several lines"""
        calls = openapi_diff.frontend_calls()

        assert ("POST", "/users/me/avatar") in calls  # written over several lines in api.js
        assert ("DELETE", "/users/me") in calls and ("PATCH", "/users/me") in calls
        assert ("GET", "/listings/me") in calls  # requestAll is a GET
        assert len(calls) >= 80

    def test_live_check_finds_nothing_missing_on_this_backend(self, client):
        """TC-API-CON-003 | - | - | positive | the --live classification reports no missing route against this commit's backend"""
        missing = openapi_diff.check_live("in-process", openapi_diff.frontend_calls(), send=_in_process(client))

        assert missing == []

    def test_live_check_reports_missing_routes(self, client):
        """TC-API-CON-004 | - | - | negative | an unknown path, a wrong method and a path that falls through to /listings/{id} are all reported"""
        calls = {("GET", "/no-such-route"), ("DELETE", "/auth/me"), ("GET", "/listings/no-such-view"), ("GET", "/pickup-areas")}

        missing = openapi_diff.check_live("in-process", calls, send=_in_process(client))

        assert sorted(missing) == ["DELETE /auth/me", "GET /listings/no-such-view", "GET /no-such-route"]

    @pytest.mark.parametrize(
        "dropped",
        [
            lambda: openapi_diff.urllib.error.URLError(ConnectionResetError(10054, "connection reset")),
            lambda: http.client.RemoteDisconnected("Remote end closed connection without response"),
        ],
        ids=["url-error", "remote-disconnected"],
    )
    def test_live_probe_retries_a_dropped_connection_once(self, monkeypatch, dropped):
        """TC-API-CON-005 | - | - | positive | one dropped connection (both forms seen against Cloud Run) is retried instead of crashing the check"""
        attempts = []

        class Answer:
            status = 200

            def read(self, _size):
                return b"{}"

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        def flaky(request, timeout):
            attempts.append(request.full_url)
            if len(attempts) == 1:
                raise dropped()
            return Answer()

        monkeypatch.setattr(openapi_diff.urllib.request, "urlopen", flaky)
        monkeypatch.setattr(openapi_diff.time, "sleep", lambda _s: None)

        assert openapi_diff.probe("https://api.example", "GET", "/pickup-areas") == (200, "{}")
        assert len(attempts) == 2

    def test_unreachable_route_is_reported_not_passed(self):
        """TC-API-CON-006 | - | - | negative | a call that still cannot be reached counts against the check; it is never treated as served"""
        missing = openapi_diff.check_live("x", {("GET", "/pickup-areas")}, send=lambda *_: (0, "unreachable: connection reset"))

        assert missing == ["GET /pickup-areas"]
