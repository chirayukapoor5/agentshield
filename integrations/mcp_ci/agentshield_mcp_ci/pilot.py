"""Local MCP stdio front end for the enterprise governance gateway."""

import os
from uuid import uuid4

from mcp.server import MCPServer
from agentshield_guard.gateway import GatewayClient, GatewayError


def main():
    agent_token = os.environ.get("AGENTSHIELD_AGENT_TOKEN")
    if not agent_token:
        raise SystemExit("Set AGENTSHIELD_AGENT_TOKEN to an issued pilot credential")
    client = GatewayClient(os.environ.get("AGENTSHIELD_GATEWAY_URL", "http://127.0.0.1:8000"), agent_token)
    server = MCPServer("AgentShield Enterprise Governance Pilot")
    workflow = str(uuid4())

    def invoke(tool, arguments):
        try:
            return client.call(tool, arguments, workflow_id=workflow)
        except GatewayError as exc:
            return {"status": "gateway_error", "code": exc.code}

    @server.tool()
    def list_ci_runs(limit: int = 10) -> dict:
        return invoke("list_ci_runs", {"limit": limit})

    @server.tool()
    def get_test_summary(run_id: int) -> dict:
        return invoke("get_test_summary", {"run_id": run_id})

    @server.tool()
    def get_ci_run(run_id: int) -> dict:
        return invoke("get_ci_run", {"run_id": run_id})

    @server.tool()
    def propose_incident(run_id: int, queue: str, severity: str) -> dict:
        return invoke("create_incident", {"run_id": run_id, "queue": queue, "severity": severity})

    @server.tool()
    def execute_approved_action(action_id: str) -> dict:
        try:
            action = client.status(action_id)
            return client.execute(action_id, action["tool"], action["arguments"])
        except (GatewayError, ValueError):
            return {"status": "action_unavailable"}

    server.run(transport="stdio")


if __name__ == "__main__":
    main()

