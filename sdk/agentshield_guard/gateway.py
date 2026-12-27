"""Thin client for enterprise gateway handlers used by the existing Guard SDK."""

from __future__ import annotations

import json
from math import isfinite
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import UUID, uuid4


class GatewayError(RuntimeError):
    def __init__(self, status: int, code: str):
        super().__init__(code)
        self.status = status
        self.code = code
        self.retryable = status in {0, 429, 502, 503, 504}


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class GatewayClient:
    """Gateway scope and policy remain authoritative for every handler call."""

    def __init__(self, url: str, agent_token: str, *, timeout: float = 10):
        address = urlsplit(url)
        if (address.scheme not in {"https", "http"} or not address.hostname
                or address.username or address.password or address.query or address.fragment or address.path not in ("", "/")
                or (address.scheme == "http" and address.hostname not in {"127.0.0.1", "localhost", "::1"})):
            raise ValueError("Use a trusted HTTPS origin or a loopback HTTP origin")
        if not isinstance(agent_token, str) or not agent_token or any(char.isspace() for char in agent_token):
            raise ValueError("Provide the issued agent token without whitespace")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not isfinite(timeout) or not 0 < timeout <= 120:
            raise ValueError("Use a request timeout above zero and at most 120 seconds")
        self.base = url.rstrip("/") + "/api/v2/governance"
        self._agent_token = agent_token
        self._timeout = timeout
        self._opener = build_opener(ProxyHandler({}), _NoRedirect())

    def _request(self, method, path, body=None):
        data = json.dumps(body, allow_nan=False).encode() if body is not None else None
        request = Request(self.base + path, method=method, data=data,
                          headers={"Authorization": f"Bearer {self._agent_token}", "Content-Type": "application/json"})
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                return json.loads(response.read(262_144))
        except HTTPError as exc:
            with exc:
                try:
                    code = json.loads(exc.read(4096)).get("detail", "gateway_error")
                except (ValueError, AttributeError):
                    code = "gateway_error"
            raise GatewayError(exc.code, code if isinstance(code, str) else "gateway_error") from None
        except (URLError, TimeoutError, ValueError):
            raise GatewayError(0, "gateway_unavailable") from None

    def submit(self, tool, arguments, *, workflow_id, request_id=None, parent_id=None, evidence_snapshot=None):
        return self._request("POST", "/actions", {
            "tool": tool, "arguments": arguments, "workflow_id": str(UUID(str(workflow_id))),
            "request_id": str(UUID(str(request_id))) if request_id else str(uuid4()),
            "parent_id": str(UUID(str(parent_id))) if parent_id else None,
            **({"evidence_snapshot": evidence_snapshot} if evidence_snapshot is not None else {}),
        })

    def incident_evidence(self, run_id, *, workflow_id):
        return self._request("POST", "/incident-evidence", {
            "run_id": run_id, "workflow_id": str(UUID(str(workflow_id))),
        })

    def status(self, action_id):
        return self._request("GET", f"/actions/{UUID(str(action_id))}")

    def execute(self, action_id, tool, arguments):
        return self._request("POST", f"/actions/{UUID(str(action_id))}/execute",
                             {"tool": tool, "arguments": arguments})

    def reconcile(self, action_id, *, retry=False):
        """Check the independent receipt. Retry only with the same dispatch identity."""
        query = "?retry=true" if retry else ""
        return self._request("POST", f"/actions/{UUID(str(action_id))}/reconcile{query}")

    def call(self, tool, arguments, *, workflow_id, request_id=None):
        action = self.submit(tool, arguments, workflow_id=workflow_id, request_id=request_id)
        return self.execute(action["id"], tool, arguments) if action["state"] == "allowed" else {"action": action}

    def handlers(self, tools, *, workflow_id):
        def handler(tool):
            def invoke(**arguments):
                return self.call(tool, arguments, workflow_id=workflow_id)
            return invoke
        return {tool: handler(tool) for tool in tools}
