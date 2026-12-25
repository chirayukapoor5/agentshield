"""Runnable basic and OpenAI-compatible examples for the offline governance pilot."""

import argparse
import json
import os
from uuid import uuid4

from agentshield_guard import AgentShield, ToolPolicy, dispatch_chat_tool_calls
from agentshield_guard.gateway import GatewayClient, GatewayError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--mode", choices=["python", "openai"], default="python")
    parser.add_argument("--propose", action="store_true", help="Propose an isolated support ticket")
    parser.add_argument("--resume", help="Execute the exact saved action after approval")
    args = parser.parse_args()
    credential = os.environ.get("AGENTSHIELD_AGENT_TOKEN")
    if not credential:
        parser.error("Set AGENTSHIELD_AGENT_TOKEN to the issued pilot agent credential")
    client = GatewayClient(args.url, credential)
    workflow = str(uuid4())
    try:
        if args.resume:
            action = client.status(args.resume)
            result = client.reconcile(action["id"]) if action["state"] == "dispatch_pending" else client.execute(
                action["id"], action["tool"], action["arguments"],
            )
        elif args.propose:
            result = client.submit("create_incident", {"run_id": 9002, "queue": "ops", "severity": "major"},
                                   workflow_id=workflow, request_id=str(uuid4()))
        elif args.mode == "python":
            result = client.call("list_ci_runs", {"limit": 5}, workflow_id=workflow, request_id=str(uuid4()))
        else:
            tool = "get_test_summary"
            shield = AgentShield(ToolPolicy(read_only_tools=frozenset({tool})))
            handlers = client.handlers([tool], workflow_id=workflow)
            result = dispatch_chat_tool_calls(shield, handlers, [{
                "id": "offline_fixture_call", "type": "function",
                "function": {"name": tool, "arguments": json.dumps({"run_id": 9002})},
            }])
    except GatewayError as exc:
        parser.exit(1, f"Gateway returned {exc.status}: {exc.code}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
