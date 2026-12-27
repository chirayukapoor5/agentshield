"""Verify the integrated review workflow against a running isolated Compose project."""

import argparse
import json
import os
from pathlib import Path
import subprocess
from uuid import uuid4

import httpx
from agentshield_guard.gateway import GatewayClient, GatewayError
from playwright.sync_api import expect, sync_playwright

from verify_governance_browser import GOV, auth

RECEIPT = """
import json, os, sys, urllib.error, urllib.request
from pathlib import Path
token = Path(os.environ["GOVERNANCE_SANDBOX_KEY_FILE"]).read_text().strip()
req = urllib.request.Request("http://127.0.0.1:8100/receipts/" + sys.argv[1] + "/" + sys.argv[2],
                             headers={"Authorization": "Bearer " + token})
try:
    with urllib.request.urlopen(req, timeout=3) as response:
        print(response.read().decode())
except urllib.error.HTTPError as error:
    if error.code != 404:
        raise
    print(json.dumps(None))
"""


def sandbox_receipt(container, tenant, action):
    result = subprocess.run(["docker", "exec", container, "python", "-c", RECEIPT, str(tenant), action],
                            capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def login(page, web, email, password):
    page.goto(web + "/governance", wait_until="networkidle", timeout=60_000)
    page.get_by_label("Email").fill(email)
    page.get_by_label("Password").fill(password)
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("heading", name="Approval inbox")).to_be_visible(timeout=15_000)


def verify(args, operator):
    password = operator["password"]
    reviewer = auth(args.api, operator["reviewer"], password)
    admin = auth(args.api, operator["admin"], password)
    tenant = httpx.get(args.api + GOV + "/me", headers=reviewer).json()["organization_id"]
    agent = GatewayClient(args.api, operator["agent_token"])
    workflow = str(uuid4())
    ci = agent.call("get_test_summary", {"run_id": 9002}, workflow_id=workflow)
    assert ci["result"]["report"]["failed"] == 1
    bundle = agent.incident_evidence(9002, workflow_id=workflow)
    correct = {"run_id": 9002, "queue": "ops", "severity": "routine"}
    if args.negative:
        group = next(group for group in bundle["groups"] if group["category"] == "checkout-ownership")
        assert group["status"] == "missing_or_inaccessible" and not group["passages"]
        denied = agent.submit("create_incident", correct, workflow_id=workflow, evidence_snapshot=bundle["snapshot"])
        assert denied["state"] == "denied"
        try:
            agent.execute(denied["id"], "create_incident", correct)
        except GatewayError as error:
            assert error.status == 409
        else:
            raise AssertionError("Denied action unexpectedly executed")
        assert sandbox_receipt(args.ticket_container, tenant, denied["id"]) is None
        return {"negative": "blocked with no independent receipt", "workflow_id": workflow, "action_id": denied["id"]}

    wrong = agent.submit("create_incident", {**correct, "queue": "security"}, workflow_id=workflow,
                         evidence_snapshot=bundle["snapshot"])
    assert wrong["state"] == "pending"
    assert sandbox_receipt(args.ticket_container, tenant, wrong["id"]) is None
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1365, "height": 940})
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        login(page, args.web, operator["reviewer"], password)

        def open_evidence(team):
            card = page.locator("article").filter(has_text=team)
            expect(card.get_by_role("button", name="Record decision")).to_be_disabled()
            card.get_by_label("Decision").select_option("request_changes")
            expect(card.get_by_role("button", name="Record decision")).to_be_enabled()
            card.get_by_label("Decision").select_option("approve")
            card.get_by_role("button", name="Load evidence").click()
            expect(card.get_by_text("Assignment queue: ops.", exact=False)).to_be_visible(timeout=10_000)
            expect(card.get_by_text("checkout-ownership.md · version 1", exact=False)).to_be_visible()
            return card

        card = open_evidence("Information Security")
        page.screenshot(path=args.screenshots / "incident-review.png", full_page=True, animations="disabled")
        card.get_by_label("Decision").select_option("request_changes")
        card.get_by_label("Reason").select_option("incorrect_queue")
        card.get_by_role("button", name="Record decision").click()
        expect(page.get_by_text("Review decision recorded")).to_be_visible()
        assert agent.status(wrong["id"])["state"] == "changes_requested"
        assert sandbox_receipt(args.ticket_container, tenant, wrong["id"]) is None

        revised = agent.submit("create_incident", correct, workflow_id=workflow, parent_id=wrong["id"],
                               evidence_snapshot=bundle["snapshot"])
        assert revised["state"] == "pending"
        page.get_by_role("button", name="Refresh").click()
        card = open_evidence("IT Operations")
        card.get_by_role("button", name="Record decision").click()
        expect(page.get_by_text("Review decision recorded")).to_be_visible()
        assert agent.status(revised["id"])["state"] == "approved"
        result = agent.execute(revised["id"], "create_incident", correct)
        receipt = sandbox_receipt(args.ticket_container, tenant, revised["id"])
        assert receipt["receipt_id"] == result["result"]["receipt_id"]
        assert receipt["ticket_id"] == result["result"]["ticket_id"]
        assert result["action"]["state"] == "succeeded"
        page.get_by_role("button", name="Overview").click()
        expect(page.get_by_role("cell", name="ops", exact=True)).to_be_visible()
        expect(page.get_by_role("cell", name=receipt["receipt_id"], exact=True)).to_be_visible()
        page.screenshot(path=args.screenshots / "incident-ticket.png", full_page=True, animations="disabled")
        assert not errors, errors
    events = httpx.get(args.api + GOV + "/events", params={"workflow": workflow}, headers=admin)
    events.raise_for_status()
    kinds = {row["kind"] for row in events.json()}
    assert {"evidence_selected", "policy_evaluated", "approval_decided", "evidence_rechecked",
            "execution_dispatched", "result_verified", "execution_succeeded"} <= kinds
    assert "Assignment queue: ops." not in events.text
    return {"workflow_id": workflow, "receipt": receipt, "audit_events": sorted(kinds)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", default="http://127.0.0.1:8000")
    parser.add_argument("--web", default="http://127.0.0.1:3000")
    parser.add_argument("--ticket-container", default="incident-evidence-ticketing-1")
    parser.add_argument("--screenshots", type=Path, required=True)
    parser.add_argument("--negative", action="store_true")
    args = parser.parse_args()
    args.screenshots.mkdir(parents=True, exist_ok=True)
    operator = json.loads(Path(os.environ["AGENTSHIELD_BROWSER_TEST_STATE"]).read_text(encoding="utf-8"))
    print(json.dumps(verify(args, operator), indent=2))


if __name__ == "__main__":
    main()
