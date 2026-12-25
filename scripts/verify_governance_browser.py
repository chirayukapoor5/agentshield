"""Verify the live local dashboard against a fresh synthetic pilot tenant."""

import argparse
import os
from pathlib import Path
from uuid import uuid4

from agentshield_guard.gateway import GatewayClient
from playwright.sync_api import expect, sync_playwright


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", default="http://127.0.0.1:3000")
    parser.add_argument("--api", default="http://127.0.0.1:8000")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    client = GatewayClient(args.api, os.environ["AGENTSHIELD_AGENT_TOKEN"])
    workflow = str(uuid4())
    ci = client.call("get_test_summary", {"run_id": 9002}, workflow_id=workflow)
    assert ci["result"]["report"]["failed"] == 1
    arguments = {"run_id": 9002, "queue": "ops", "severity": "major"}
    action = client.submit("create_incident", arguments, workflow_id=workflow)
    assert action["state"] == "pending"
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)

    def capture(page, name):
        if args.screenshots:
            page.screenshot(path=args.screenshots / f"v2-{name}.png", full_page=True, animations="disabled")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 1050}, device_scale_factor=1)
        page.goto(args.web + "/governance", wait_until="networkidle")
        page.get_by_label("Email").fill(os.environ["AGENTSHIELD_REVIEWER_EMAIL"])
        page.get_by_label("Password").fill(os.environ["AGENTSHIELD_REVIEWER_PASSWORD"])
        page.get_by_role("button", name="Sign in").click()
        expect(page.get_by_role("heading", name="Governance overview")).to_be_visible()
        page.get_by_role("button", name="Approval inbox").click()
        proposal = page.locator("article").filter(has_text=action["id"])
        expect(proposal.get_by_text("Fixture CI run 9002", exact=False)).to_be_visible()
        capture(page, "approval-inbox")
        proposal.get_by_label("Active review seconds (optional)").fill("8")
        proposal.get_by_role("button", name="Record decision").click()
        expect(page.get_by_text("Review decision recorded")).to_be_visible()
        assert client.status(action["id"])["state"] == "approved"
        outcome = client.execute(action["id"], "create_incident", arguments)
        assert outcome["action"]["state"] == "succeeded"
        page.get_by_role("button", name="Overview").click()
        expect(page.get_by_text(action["id"], exact=True)).to_be_visible()
        capture(page, "overview")
        page.get_by_role("button", name="Analytics").click()
        page.get_by_label("Workflow ID", exact=True).fill(workflow)
        page.get_by_role("button", name="Apply filters").click()
        expect(page.get_by_text("100.0% (1/1)", exact=True).first).to_be_visible()
        expect(page.get_by_text("8.00 s", exact=True).first).to_be_visible()
        capture(page, "analytics")

        page.get_by_role("button", name="Audit history").click()
        expect(page.get_by_text("execution succeeded", exact=True).first).to_be_visible()
        expect(page.get_by_text(action["id"], exact=True).first).to_be_visible()
        page.get_by_role("button", name="Experiments").click()
        expect(page.get_by_role("cell", name="context aware", exact=True)).to_be_visible()
        capture(page, "experiments")
        page.set_viewport_size({"width": 390, "height": 844})
        page.get_by_role("button", name="Overview").click()
        expect(page.get_by_role("heading", name="Governance overview")).to_be_visible()
        expect(page.get_by_text("Synthetic demonstration", exact=True)).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        browser.close()
    print("Chromium verified sign-in, approval, mock execution, audit, filtered analytics, experiments and mobile layout.")


if __name__ == "__main__":
    main()
