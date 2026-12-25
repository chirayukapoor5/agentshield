"""Exercise the browser, gateway and independently stored ticket receipts."""

import argparse
import json
import os
from pathlib import Path
from time import perf_counter
from tempfile import TemporaryDirectory
from uuid import uuid4

import httpx
from agentshield_guard.gateway import GatewayClient, GatewayError
from playwright.sync_api import expect, sync_playwright

GOV = "/api/v2/governance"


def auth(api, email, password):
    response = httpx.post(api + "/api/v1/auth/login", data={"username": email, "password": password})
    response.raise_for_status()
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def verify(args, screenshots):
    agent = GatewayClient(args.api, os.environ["AGENTSHIELD_AGENT_TOKEN"])
    other = GatewayClient(args.api, os.environ["AGENTSHIELD_OTHER_AGENT_TOKEN"])
    admin = auth(args.api, os.environ["AGENTSHIELD_ADMIN_EMAIL"], os.environ["AGENTSHIELD_REVIEWER_PASSWORD"])
    reviewer = auth(args.api, os.environ["AGENTSHIELD_REVIEWER_EMAIL"], os.environ["AGENTSHIELD_REVIEWER_PASSWORD"])
    other_reviewer = auth(args.api, os.environ["AGENTSHIELD_OTHER_REVIEWER_EMAIL"], os.environ["AGENTSHIELD_REVIEWER_PASSWORD"])
    registration = httpx.post(args.api + GOV + "/agents", headers=admin, json={
        "label": "scope verification", "tools": ["list_ci_runs"],
    })
    registration.raise_for_status()
    read_agent = GatewayClient(args.api, registration.json()["credential"])
    workflow = str(uuid4())
    ci = agent.call("get_test_summary", {"run_id": 9002}, workflow_id=workflow)
    assert ci["result"]["report"]["failed"] == 1
    correct = {"run_id": 9002, "queue": "ops", "severity": "major"}
    denied = read_agent.submit("create_incident", correct, workflow_id=str(uuid4()))
    assert denied["state"] == "denied"
    expect_block(lambda: read_agent.execute(denied["id"], "create_incident", correct), 409)
    proposal = agent.submit("create_incident", {**correct, "queue": "security"}, workflow_id=workflow)
    assert proposal["state"] == "pending"
    expect_block(lambda: other.status(proposal["id"]), 404)
    assert httpx.get(args.api + GOV + "/approvals", headers=other_reviewer).json() == []
    receipt_key = Path(os.environ["AGENTSHIELD_E2E_SANDBOX_KEY_FILE"]).read_text().strip()
    tenant = httpx.get(args.api + GOV + "/me", headers=reviewer).json()["organization_id"]

    def receipts():
        response = httpx.get(args.sandbox + f"/tickets/{tenant}", headers={"Authorization": f"Bearer {receipt_key}"})
        response.raise_for_status()
        return response.json()

    assert receipts() == []

    def capture(page, name):
        page.screenshot(path=screenshots / f"v21-{name}.png", full_page=True, animations="disabled")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 1050}, device_scale_factor=1)
        page.goto(args.web + "/governance", wait_until="networkidle")
        page.get_by_label("Email").fill(os.environ["AGENTSHIELD_REVIEWER_EMAIL"])
        page.get_by_label("Password").fill(os.environ["AGENTSHIELD_REVIEWER_PASSWORD"])
        page.get_by_role("button", name="Sign in").click()
        expect(page.get_by_role("heading", name="Approval inbox")).to_be_visible()
        card = page.locator("article").filter(has_text="Information Security")
        expect(card.get_by_text("Fixture CI run 9002", exact=False)).to_be_visible()
        capture(page, "request-review")
        card.get_by_label("Decision").select_option("request_changes")
        card.get_by_label("Reason").select_option("incorrect_queue")
        card.get_by_role("button", name="Record decision").click()
        expect(page.get_by_text("Review decision recorded")).to_be_visible()
        assert agent.status(proposal["id"])["state"] == "changes_requested"
        assert receipts() == []

        revised = agent.submit("create_incident", correct, workflow_id=workflow, parent_id=proposal["id"])
        assert revised["state"] == "pending"
        page.get_by_role("button", name="Refresh").click()
        card = page.locator("article").filter(has_text="IT Operations")
        expect(card.get_by_role("button", name="Record decision")).to_be_visible()
        card.get_by_role("button", name="Record decision").click()
        expect(page.get_by_text("Review decision recorded")).to_be_visible()
        assert agent.status(revised["id"])["state"] == "approved"
        expect_block(lambda: agent.execute(revised["id"], "create_incident", {**correct, "queue": "security"}), 409)
        assert receipts() == []
        start = perf_counter()
        outcome = agent.execute(revised["id"], "create_incident", correct)
        dispatch_ms = (perf_counter() - start) * 1000
        recovery_ms = None
        if args.timeout_recovery:
            assert outcome["action"]["state"] == "dispatch_pending"
            assert len(receipts()) == 1
            start = perf_counter()
            outcome = agent.reconcile(revised["id"], retry=True)
            recovery_ms = (perf_counter() - start) * 1000
        assert outcome["action"]["state"] == "succeeded"
        assert outcome["result"]["source"] == "independent_sandbox"
        expect_block(lambda: agent.execute(revised["id"], "create_incident", correct), 409)
        downstream = receipts()
        assert len(downstream) == 1 and downstream[0]["action"] == revised["id"]
        assert downstream[0]["receipt_id"] == outcome["result"]["receipt_id"]

        page.get_by_role("button", name="Overview").click()
        expect(page.get_by_text(revised["id"], exact=True)).to_be_visible()
        capture(page, "completed-ticket")
        page.get_by_label("Workspace view").select_option("Manager")
        page.get_by_role("button", name="Analytics").click()
        page.get_by_label("Workflow ID", exact=True).fill(workflow)
        page.get_by_role("button", name="Apply filters").click()
        expect(page.get_by_text("100.0% (1/1)", exact=True).first).to_be_visible()
        metrics = httpx.get(args.api + GOV + "/analytics", params={"workflow": workflow}, headers=reviewer).json()
        assert metrics["requests"] == 3 and metrics["original_proposals"] == 2
        assert metrics["modified_resubmissions"] == metrics["changes_requested"] == 1
        assert metrics["approved_unchanged"] == 0 and metrics["approved_after_changes"] == 1
        assert metrics["blocked_workaround_events"] == 2 and metrics["execution_successes"] == 2
        assert metrics["ticket_completion_rate"]["numerator"] == 1
        capture(page, "analytics")

        page.get_by_role("button", name="Audit history").click()
        events = httpx.get(args.api + GOV + "/events", params={"workflow": workflow}, headers=reviewer).json()
        receipt_events = [event for event in events if event["kind"] == "execution_succeeded" and
                          event["correlation_id"] == revised["id"]]
        assert len(receipt_events) == 1 and receipt_events[0]["data"]["receipt_id"] == downstream[0]["receipt_id"]
        expect(page.get_by_role("row").filter(has_text="workaround blocked").filter(has_text=revised["id"])).to_have_count(2)
        capture(page, "audit")
        page.set_viewport_size({"width": 390, "height": 844})
        page.get_by_label("Workspace view").select_option("Employee")
        expect(page.get_by_role("heading", name="Approval inbox")).to_be_visible()
        page.get_by_role("checkbox", name="Include completed or expired").check()
        expect(page.get_by_text("Completed · ticket created", exact=True)).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        capture(page, "mobile")
        if args.verify_study:
            page.goto(args.web + "/governance/study")
            begin_study = page.get_by_role("button", name="Start the study")
            expect(begin_study).to_be_disabled()
            page.get_by_role("checkbox", name="I agree", exact=False).check()
            begin_study.click()
            expect(page.get_by_text("Request 1 of 6", exact=True)).to_be_visible()
            page.get_by_role("button", name="Withdraw my responses").click()
            expect(page.get_by_role("status")).to_have_text("Your session has been excluded from study results.")
            summary = httpx.get(args.api + GOV + "/study/summary", headers=admin)
            summary.raise_for_status()
            assert summary.json()["consented"] == 0
            print("Chromium verified study consent and withdrawal in the isolated test database.")
        browser.close()
    if os.environ.get("AGENTSHIELD_E2E_RESULTS"):
        artifact = {
            "configuration": "loopback independent SQLite ticket service",
            "timing_unit": "ms", "sample_size": 1,
            "dispatch_until_response": round(dispatch_ms, 2),
            "reconcile_after_timeout": round(recovery_ms, 2) if recovery_ms is not None else None,
            "independent_tickets_after_replay": len(downstream),
            "tested_lost_response_after_commit": args.timeout_recovery,
        }
        Path(os.environ["AGENTSHIELD_E2E_RESULTS"]).write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")


def expect_block(operation, status):
    try:
        operation()
    except GatewayError as exc:
        assert exc.status == status
    else:
        raise AssertionError(f"Expected gateway response {status}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", default="http://127.0.0.1:3000")
    parser.add_argument("--api", default="http://127.0.0.1:8000")
    parser.add_argument("--sandbox", default="http://127.0.0.1:8100")
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--timeout-recovery", action="store_true")
    parser.add_argument("--verify-study", action="store_true", help="Enroll and withdraw only in a disposable test database")
    args = parser.parse_args()
    with TemporaryDirectory() as temporary:
        stage = Path(temporary)
        verify(args, stage)
        if args.screenshots:
            args.screenshots.mkdir(parents=True, exist_ok=True)
            for image in stage.glob("*.png"):
                (args.screenshots / image.name).write_bytes(image.read_bytes())
    print("Chromium verified correction, approval, tenant isolation, independent receipt, audit, analytics and mobile layout.")


if __name__ == "__main__":
    main()
