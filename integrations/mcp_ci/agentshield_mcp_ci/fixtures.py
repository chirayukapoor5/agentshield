"""Synthetic CI fixtures shared by the standalone demo and local gateway."""

from typing import Any

from .server import create_server


class FixtureGitHub:
    """Clearly synthetic CI metadata used only by the offline demonstration."""
    is_fixture = True

    def list_runs(self, workflow: str | None = None, limit: int = 10) -> list[dict[str, Any]]:
        records = [
            {"id": 9002, "workflow": "research", "branch": "research/multilingual-injection-2026",
             "created_at": "2026-11-13T11:00:00Z", "status": "completed", "conclusion": "failure",
             "html_url": "https://github.com/chirayukapoor5/agentshield/actions/runs/9002"},
            {"id": 9001, "workflow": "sdk", "branch": "research/multilingual-injection-2026",
             "created_at": "2026-11-13T10:00:00Z", "status": "completed", "conclusion": "success",
             "html_url": "https://github.com/chirayukapoor5/agentshield/actions/runs/9001"},
        ]
        return [row for row in records if workflow is None or row["workflow"] == workflow][:limit]

    def get_run(self, run_id: int) -> dict[str, Any]:
        if run_id not in (9001, 9002):
            raise LookupError("not_found")
        return {"id": run_id, "workflow": "sdk" if run_id == 9001 else "research",
                "branch": "research/multilingual-injection-2026", "status": "completed",
                "conclusion": "success" if run_id == 9001 else "failure",
                "created_at": "2026-11-13T10:00:00Z", "updated_at": "2026-11-13T11:00:00Z",
                "html_url": f"https://github.com/chirayukapoor5/agentshield/actions/runs/{run_id}", "jobs": [
                    {"number": 1, "status": "completed", "conclusion": "success" if run_id == 9001 else "failure",
                     "failed_steps": [] if run_id == 9001 else [3]}]}


class FixtureReports:
    """Synthetic aggregate report for the offline demonstration."""
    is_fixture = True

    def get_report(self, run_id: int, python_version: str | None = None) -> dict[str, Any] | None:
        if run_id != 9002 or python_version not in (None, "3.12"):
            return None
        return {"schema_version": 1, "run_id": 9002, "python_version": "3.12",
                "passed": 18, "failed": 1, "skipped": 0, "errors": 0, "total": 19,
                "duration_seconds": 2.4, "failed_tests": ["a" * 64], "is_fixture": True}


def create_fixture_server():
    """Return an MCP server backed only by explicitly labeled fixtures."""
    return create_server(FixtureGitHub(), FixtureReports())


