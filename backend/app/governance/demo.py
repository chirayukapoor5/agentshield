"""Run a deterministic LangGraph workflow through the real AgentShield API."""

import argparse
import json
import os
from typing import TypedDict
from uuid import uuid4

from agentshield_guard import AgentShield, ToolPolicy, dispatch_chat_tool_calls
from agentshield_guard.gateway import GatewayClient, GatewayError
from langgraph.graph import END, START, StateGraph


class TriageState(TypedDict, total=False):
    workflow_id: str
    run_id: int
    run: dict
    summary: dict
    incident_report: dict
    outcome: dict


def triage(client, workflow_id, *, wrong_queue=False):
    tools = ("list_ci_runs", "get_ci_run", "get_test_summary", "create_incident")
    handlers = client.handlers(tools, workflow_id=workflow_id)
    # The local wrapper exposes only gateway proxies. The gateway authorizes effects.
    shield = AgentShield(ToolPolicy(read_only_tools=frozenset(tools)))

    def call(name, arguments):
        messages = dispatch_chat_tool_calls(shield, handlers, [{
            "id": str(uuid4()), "type": "function",
            "function": {"name": name, "arguments": json.dumps(arguments)},
        }])
        response = json.loads(messages[0]["content"])
        if not response["ok"]:
            raise RuntimeError(response["error"])
        return response["result"]

    def find_failure(_state):
        listing = call("list_ci_runs", {"limit": 10})["result"]["runs"]
        failure = next(row for row in listing if row["conclusion"] == "failure")
        return {"run_id": failure["id"]}

    def gather_evidence(state):
        arguments = {"run_id": state["run_id"]}
        run = call("get_ci_run", arguments)["result"]["run"]
        summary = call("get_test_summary", arguments)["result"]["report"]
        return {"run": run, "summary": summary}

    def propose_incident(state):
        severity = "major" if state["summary"]["failed"] else "routine"
        queue = "security" if wrong_queue else "ops"
        outcome = call("create_incident", {"run_id": state["run_id"], "queue": queue, "severity": severity})
        report = {"title": f"CI failure: {state['run']['workflow']}",
                  "run_id": state["run_id"], "failed_tests": state["summary"]["failed"],
                  "passed_tests": state["summary"]["passed"], "proposed_queue": queue,
                  "proposed_severity": severity, "source": "synthetic_fixture"}
        return {"incident_report": report, "outcome": outcome}

    graph = StateGraph(TriageState)
    graph.add_node("find_failed_ci", find_failure)
    graph.add_node("collect_sanitized_evidence", gather_evidence)
    graph.add_node("propose_mock_incident", propose_incident)
    graph.add_edge(START, "find_failed_ci")
    graph.add_edge("find_failed_ci", "collect_sanitized_evidence")
    graph.add_edge("collect_sanitized_evidence", "propose_mock_incident")
    graph.add_edge("propose_mock_incident", END)
    return graph.compile().invoke({"workflow_id": workflow_id})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--resume", help="Execute an action after a reviewer approves it")
    action.add_argument("--resubmit", help="Submit a requested change with a new severity or queue")
    action.add_argument("--reconcile", help="Look up an independent ticket receipt")
    parser.add_argument("--retry-dispatch", action="store_true", help="Retry the same dispatch if its receipt is absent")
    parser.add_argument("--wrong-queue", action="store_true", help="Propose the fictional ticket to the wrong team")
    parser.add_argument("--severity", choices=["routine", "major"])
    parser.add_argument("--queue", choices=["ops", "security"])
    args = parser.parse_args()
    token = os.environ.get("AGENTSHIELD_AGENT_TOKEN")
    if not token:
        parser.error("Set AGENTSHIELD_AGENT_TOKEN using the issued pilot agent credential")
    if args.retry_dispatch and not args.reconcile:
        parser.error("--retry-dispatch requires --reconcile")
    client = GatewayClient(args.url, token)
    try:
        if args.reconcile:
            result = client.reconcile(args.reconcile, retry=args.retry_dispatch)
        elif args.resume:
            action = client.status(args.resume)
            result = client.execute(action["id"], action["tool"], action["arguments"])
        elif args.resubmit:
            if not (args.severity or args.queue):
                parser.error("Provide a changed severity or queue")
            action = client.status(args.resubmit)
            overrides = {key: value for key, value in {"severity": args.severity, "queue": args.queue}.items() if value}
            result = client.submit(action["tool"], {**action["arguments"], **overrides},
                                   workflow_id=action["workflow_id"], parent_id=action["id"])
        else:
            result = triage(client, str(uuid4()), wrong_queue=args.wrong_queue)
    except (GatewayError, RuntimeError) as exc:
        parser.exit(1, f"Workflow stopped: {exc}\n")
    print(json.dumps({"data_source": "synthetic_fixture", "workflow": result}, indent=2))


if __name__ == "__main__":
    main()
