# Operations runbook

## Setup and demo

Use the repository README for Compose or laptop setup. V2 requires the Alembic migration. Run `python -m alembic current` in `backend` and expect `0003_review_study`. Health as a signed-in user reports the storage dialect, active policy and organization audit count.

The CI demo runs offline. It prints a synthetic workflow and pending action ID. Approve using a reviewer account. The agent CLI then resumes using that action ID. The mocked ticket row, execution outcome event and audit correlation ID should agree.

## Troubleshooting

| Symptom | Action |
|---|---|
| 401 | Verify the credential type, agent expiry and active owner. Restart invalidates browser sessions unless an operator configures a stable secret. |
| 403 | Confirm membership and the role. The agent owner cannot approve its own proposal. |
| 404 | Verify organization and agent ownership. Compare action or organization IDs inside the correct tenant. |
| 409 | Check action state and audit. Replace expired or invalidated actions with a fresh proposal. Review changed arguments under a fresh authorization. Use a parent-linked proposal to retry a controlled failure. |
| 503 | Check database availability, migration status and disk health. The ticket, action state and audit write roll back together. Query action status before retrying after an uncertain network response. |
| Growing review queue | Look at median and P95 by agent, verify active staffing, check deadline reconciliation and inspect retry/timeout evidence. |
| Escalation | Administrators can review escalated entries in the inbox. The scheduler defaults off in the base app and is enabled in the pilot profiles. Reviewers can trigger reconciliation on demand. |

Run Uvicorn with one worker in the lightweight profile. Bind browser and API ports to loopback. Keep live-model calls disabled. Store operator-generated secrets outside Git. Backup SQLite consistently using its online backup API or with the service stopped. For PostgreSQL use a consistent backup and verify a restore into an isolated database. Record policy versions and ticket IDs before testing restoration. Stop Compose services with `docker compose -f docker-compose.pilot.yml down` to preserve data.

## Boundary and recovery

Compose includes a separate local ticket connector. Real SaaS ticketing remains outside the pilot. When modifying policy or role configuration use a controlled tenant audit and recheck existing authorizations. Clear current browser sessions by signing out. Revoke a suspected agent credential and reissue new scoped access. Restrict mock pilot ports to loopback and protect the artifact store. Define retention before enabling personal or production data. The local append controls do not address database owners or backup modification.

For HTTP 202, reconcile the existing action with the demo's --reconcile option before trying --retry-dispatch. Preserve both the gateway database and the independent sandbox data volume in local backups.
