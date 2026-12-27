"""Authoritative context and deterministic authorization for the registered tools."""

from dataclasses import dataclass

from pydantic import ValidationError

from .schemas import CreateIncident, ListCI, ReadCI

MODELS = {
    "list_ci_runs": ListCI,
    "get_ci_run": ReadCI,
    "get_test_summary": ReadCI,
    "create_incident": CreateIncident,
}
PRECEDENCE = {"ALLOW": 0, "REQUIRE_APPROVAL": 1, "DENY": 2}


@dataclass(frozen=True)
class Decision:
    effect: str
    risk: str
    reason: str
    rule_id: str | None = None


def normalize(tool, arguments):
    model = MODELS.get(tool)
    if model is not None:
        try:
            return model.model_validate(arguments).model_dump(mode="json")
        except ValidationError:
            pass
    return None


def context_for(tool, arguments):
    write = tool == "create_incident"
    restricted = write and (arguments["queue"] == "security" or arguments["severity"] == "major")
    return {
        "data": "restricted" if restricted else "internal",
        "destination": "mock-ticketing" if write else "ci-fixtures",
        "resource": arguments["queue"] if write else "ci",
        "state_changing": write,
        "reversible": not write,
    }


def evaluate(agent, policy, tool, arguments, now, *, evidence_required=False):
    if tool not in MODELS:
        return Decision("DENY", "prohibited", "unregistered_tool")
    if tool not in agent.tools:
        return Decision("DENY", "prohibited", "missing_tool_scope")
    if arguments is None:
        return Decision("DENY", "prohibited", "invalid_arguments")
    if policy is None or policy.revoked or (policy.expires_at and policy.expires_at <= now):
        return Decision("DENY", "prohibited", "no_active_policy")
    facts = context_for(tool, arguments)
    facts.update(agent_id=agent.id, owner_id=agent.owner_id)
    matches = [
        rule for rule in policy.rules if rule["tool"] == tool
        and all(value is None or facts[key] == value for key, value in rule.items() if key in facts)
    ]
    if not matches:
        return Decision("DENY", "prohibited", "no_matching_rule")
    selected = min(matches, key=lambda rule: (-PRECEDENCE[rule["effect"]], -rule["priority"], rule["id"]))
    effect = selected["effect"]
    if effect == "DENY":
        return Decision(effect, "prohibited", "explicit_deny", selected["id"])
    if effect == "REQUIRE_APPROVAL":
        return Decision(effect, "review", "policy_requires_review", selected["id"])
    if facts["data"] == "restricted":
        return Decision("REQUIRE_APPROVAL", "review", "restricted_action_floor", selected["id"])
    if facts["state_changing"] and policy.strategy == "manual":
        return Decision("REQUIRE_APPROVAL", "review", "manual_review_strategy", selected["id"])
    if evidence_required:
        return Decision("REQUIRE_APPROVAL", "review", "evidence_review_required", selected["id"])
    return Decision("ALLOW", "low", "explicit_allow", selected["id"])


def action_preview(tool, arguments):
    if tool not in MODELS or not arguments and tool != "list_ci_runs":
        return None
    context = context_for(tool, arguments)
    consequence = "Create one incident in the isolated ticket store" if context["state_changing"] else "Read synthetic CI metadata"
    return {**context, "consequence": consequence, "source": "synthetic_fixture"}


def can_read_incident_evidence(agent, policy, run_id, now):
    return evaluate(agent, policy, "get_test_summary", {"run_id": run_id}, now).effect == "ALLOW"
