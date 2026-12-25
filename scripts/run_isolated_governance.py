"""Start isolated gateway, ticket service, and web processes for browser verification."""

import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep

import httpx

from pilot_fault_proxy import start_timeout_proxy

ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable
SEED = """
import json, os
from app.db.session import SessionLocal
from app.governance.seed import provision
with SessionLocal.begin() as db:
    password = os.environ["AGENTSHIELD_REVIEWER_PASSWORD"]
    one = provision(db, "e2e-" + os.environ["PILOT_RUN_ID"], password)
    two = provision(db, "other-" + os.environ["PILOT_RUN_ID"], password)
print(json.dumps({"AGENTSHIELD_AGENT_TOKEN":one["agent_token"],
                  "AGENTSHIELD_OTHER_AGENT_TOKEN":two["agent_token"],
                  "AGENTSHIELD_ADMIN_EMAIL":one["admin"],
                  "AGENTSHIELD_REVIEWER_EMAIL":one["reviewer"],
                  "AGENTSHIELD_OTHER_REVIEWER_EMAIL":two["reviewer"]}))
"""


def ready(url):
    deadline = monotonic() + 55
    while monotonic() < deadline:
        try:
            if httpx.get(url, timeout=3).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        sleep(.35)
    raise RuntimeError(f"Service did not become ready at {url}")


def close(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-port", type=int, default=8012)
    parser.add_argument("--sandbox-port", type=int, default=8112)
    parser.add_argument("--web-port", type=int, default=3012)
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--logs", type=Path)
    parser.add_argument("--timeout-recovery", action="store_true")
    parser.add_argument("--results", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as temporary, ExitStack() as stack:
        state = Path(temporary)
        logs = args.logs.resolve() if args.logs else state
        logs.mkdir(exist_ok=True, parents=True)
        gateway = f"http://127.0.0.1:{args.api_port}"
        ticketing = f"http://127.0.0.1:{args.sandbox_port}"
        web = f"http://127.0.0.1:{args.web_port}"
        key = state / "sandbox-key"
        key.touch(mode=0o600)
        key.write_text(secrets.token_urlsafe(48), encoding="utf-8")
        env = {
            **os.environ,
            "DATABASE_URL": os.getenv("PILOT_E2E_DATABASE_URL", f"sqlite:///{(state / 'gateway.db').as_posix()}"),
            "LEGACY_DEMO_ENABLED": "false",
            "GOVERNANCE_STUDY_ENABLED": "true",
            "CORS_ORIGINS": web,
            "NEXT_PUBLIC_API_URL": gateway,
            "GOVERNANCE_SANDBOX_URL": ticketing,
            "GOVERNANCE_SANDBOX_KEY_FILE": str(key),
            "AGENTSHIELD_E2E_SANDBOX_KEY_FILE": str(key),
            "TICKET_SANDBOX_DATABASE": str(state / "tickets.db"),
            "PILOT_RUN_ID": secrets.token_hex(4),
            "AGENTSHIELD_REVIEWER_PASSWORD": secrets.token_urlsafe(20),
        }
        if args.timeout_recovery:
            proxy, endpoint = start_timeout_proxy(ticketing)
            stack.callback(proxy.server_close)
            stack.callback(proxy.shutdown)
            env["GOVERNANCE_SANDBOX_URL"] = endpoint
            env["GOVERNANCE_SANDBOX_TIMEOUT_SECONDS"] = "0.8"
        if args.results:
            env["AGENTSHIELD_E2E_RESULTS"] = str(args.results.resolve())
        backend = ROOT / "backend"
        subprocess.run([PYTHON, "-m", "alembic", "upgrade", "head"], cwd=backend, env=env, check=True)
        subprocess.run([PYTHON, "-m", "alembic", "check"], cwd=backend, env=env, check=True)
        seed = subprocess.run([PYTHON, "-c", SEED], cwd=backend, env=env, check=True, text=True, capture_output=True)
        env.update(json.loads(seed.stdout))
        services = [
            ("ticketing", backend, [PYTHON, "-m", "uvicorn", "app.governance.sandbox:app",
                                    "--host", "127.0.0.1", "--port", str(args.sandbox_port)], ticketing + "/health"),
            ("api", backend, [PYTHON, "-m", "uvicorn", "app.main:app",
                              "--host", "127.0.0.1", "--port", str(args.api_port)], gateway + "/health"),
            ("web", ROOT / "frontend", ["node", "node_modules/next/dist/bin/next", "dev",
                                        "--hostname", "127.0.0.1", "--port", str(args.web_port)], web + "/governance"),
        ]
        for name, cwd, command, url in services:
            log = stack.enter_context((logs / (name + ".log")).open("w", encoding="utf-8"))
            process = subprocess.Popen(command, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT)
            stack.callback(close, process)
            ready(url)
        command = [PYTHON, "scripts/verify_governance_browser.py", "--web", web, "--api", gateway,
                   "--sandbox", ticketing, "--verify-study"]
        if args.timeout_recovery:
            command.append("--timeout-recovery")
        if args.screenshots:
            command.extend(["--screenshots", str(args.screenshots.resolve())])
        subprocess.run(command, cwd=ROOT, env=env, check=True)


if __name__ == "__main__":
    main()
