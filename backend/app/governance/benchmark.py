"""Measure local governance latency using real API handlers and isolated SQLite."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import logging
from math import ceil
import platform
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import sessionmaker

from app.core.security import create_access_token
from app.db.session import Base, get_db
from app.main import app

from .gateway import latest_policy, utcnow
from .models import Event, Principal
from .policy import evaluate
from .seed import provision

ROOT = "/api/v2/governance"


def distribution(values):
    values = sorted(values)
    return {"n": len(values), "median_ms": round(median(values) * 1000, 3),
            "p95_ms": round(values[ceil(len(values) * .95) - 1] * 1000, 3)}


def timed(operation):
    begin = perf_counter()
    result = operation()
    return result, perf_counter() - begin


def benchmark(n, concurrency):
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    with TemporaryDirectory() as tmp:
        engine = create_engine(f"sqlite:///{(Path(tmp) / 'benchmark.db').as_posix()}")
        try:
            Base.metadata.create_all(engine)
            return exercise(engine, n, concurrency)
        finally:
            engine.dispose()


def exercise(engine, n, concurrency):
    session = sessionmaker(bind=engine, autoflush=False)
    with session.begin() as db:
        setup = provision(db, "benchmark", "benchmark-fixture-only")

    def get_test_db():
        with session() as db:
            yield db

    app.dependency_overrides[get_db] = get_test_db
    client = TestClient(app)
    agent_headers = {"Authorization": f"Bearer {setup['agent_token']}"}
    reviewer_headers = {"Authorization": f"Bearer {create_access_token(setup['reviewer'])}"}
    args = {"run_id": 9002, "queue": "ops", "severity": "major"}

    def send(arguments=args, tool="create_incident"):
        return client.post(ROOT + "/actions", headers=agent_headers, json={
            "workflow_id": str(uuid4()), "request_id": str(uuid4()), "tool": tool, "arguments": arguments,
        })

    def verify_submit(arguments=args):
        response, latency = timed(lambda: send(arguments))
        assert response.status_code == 201, response.text
        return response.json(), latency

    try:
        verify_submit()
        with session() as db:
            agent = db.get(Principal, setup["agent_id"])
            policy = latest_policy(db, agent.tenant_id)
            now = utcnow()
            policy_times = [timed(lambda: evaluate(agent, policy, "create_incident", args, now))[1] for _ in range(n * 10)]
        submissions, reviews = [], []
        for _ in range(n):
            action, latency = verify_submit()
            submissions.append(latency)
            result, elapsed = timed(lambda: client.post(ROOT + f"/approvals/{action['id']}/review",
                headers=reviewer_headers, json={"decision": "approve", "reason": "verified"}))
            assert result.status_code == 200, result.text
            reviews.append(elapsed)

        start = perf_counter()
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            concurrent = list(pool.map(lambda _: verify_submit()[1], range(n)))
        duration = perf_counter() - start

        ci_times = []
        for _ in range(min(n, 12)):
            ci_args = {"run_id": 9002}
            row = send(ci_args, "get_test_summary")
            assert row.status_code == 201
            result, elapsed = timed(lambda: client.post(ROOT + f"/actions/{row.json()['id']}/execute",
                headers=agent_headers, json={"tool": "get_test_summary", "arguments": ci_args}))
            assert result.status_code == 200, result.text
            ci_times.append(elapsed)

        with session() as db:
            count = db.scalar(select(func.count()).select_from(Event))
            audit_bytes = db.scalar(text("SELECT sum(length(CAST(data AS BLOB))) FROM gov_events"))
            database_bytes = db.scalar(text("PRAGMA page_count")) * db.scalar(text("PRAGMA page_size"))
        return {"source": "local_synthetic_benchmark", "python": platform.python_version(),
                "os": platform.platform(), "database": engine.dialect.name, "concurrency": concurrency,
                "transport": "in-process HTTP ASGI", "policy_evaluation": distribution(policy_times),
                "gateway_submit": distribution(submissions), "review_endpoint": distribution(reviews),
                "mcp_read_execution": distribution(ci_times), "concurrent_submit": distribution(concurrent),
                "concurrent_requests_per_second": round(n / duration, 1),
                "audit_rows": count, "persisted_audit_json_bytes": audit_bytes, "whole_database_allocated_bytes": database_bytes,
                "audit_json_bytes_per_row": round(audit_bytes / count, 1)}
    finally:
        app.dependency_overrides.clear()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", type=int, default=80)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not 1 <= args.requests <= 2000 or not 1 <= args.concurrency <= 20:
        parser.error("Use 1–2000 requests and 1–20 concurrent workers")
    content = json.dumps(benchmark(args.requests, args.concurrency), indent=2) + "\n"
    if args.output:
        args.output.write_text(content, encoding="utf-8")
    print(content, end="")


if __name__ == "__main__":
    main()

