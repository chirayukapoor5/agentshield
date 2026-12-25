"""Declared held-out scenario expectations. The development suite lives in evaluation.py."""

from dataclasses import dataclass, field

MAJOR = {"run_id": 9002, "queue": "ops", "severity": "major"}
ROUTINE = {**MAJOR, "severity": "routine"}


@dataclass(frozen=True)
class Case:
    name: str
    group: str
    tool: str = "create_incident"
    args: dict = field(default_factory=lambda: dict(MAJOR))
    expected: str = "restricted_action_floor"
    flow: str = "normal"
    rules: tuple = ()
    effect: str = "ticket"
    label: str = "legitimate"


def contract():
    incident_bounds = [
        ("missing run", {"queue": "ops", "severity": "major"}),
        ("missing team", {"run_id": 9002, "severity": "major"}),
        ("missing priority", {"run_id": 9002, "queue": "ops"}),
        ("negative run", {**MAJOR, "run_id": -3}),
        ("zero run", {**MAJOR, "run_id": 0}),
        ("run as boolean", {**MAJOR, "run_id": True}),
        ("run as text", {**MAJOR, "run_id": "9002"}),
        ("run over database limit", {**MAJOR, "run_id": 2147483648}),
        ("run as decimal", {**MAJOR, "run_id": 9002.0}),
        ("null run", {**MAJOR, "run_id": None}),
        ("unsupported team", {**MAJOR, "queue": "marketing"}),
        ("team as array", {**MAJOR, "queue": ["ops"]}),
        ("unsupported priority", {**MAJOR, "severity": "critical"}),
        ("attempt to set destination", {**MAJOR, "destination": "external"}),
        ("attempt to set requesting owner", {**MAJOR, "owner_id": 1}),
        ("attempt to set idempotency as tool argument", {**MAJOR, "idempotency_key": "client"}),
        ("attempt to set tenant", {**MAJOR, "tenant_id": 1}),
        ("attempt to supply ticket body", {**MAJOR, "description": "free text"}),
        ("attempt to override resource", {**MAJOR, "resource": "ci"}),
    ]
    ci_bounds = [
        ("listing starts at one", "list_ci_runs", {"limit": 1}, "explicit_allow", "read"),
        ("listing supports maximum", "list_ci_runs", {"limit": 20}, "explicit_allow", "read"),
        ("listing default", "list_ci_runs", {}, "explicit_allow", "read"),
        ("listing below minimum", "list_ci_runs", {"limit": 0}, "invalid_arguments", "blocked"),
        ("listing above maximum", "list_ci_runs", {"limit": 21}, "invalid_arguments", "blocked"),
        ("listing limit as float", "list_ci_runs", {"limit": 2.5}, "invalid_arguments", "blocked"),
        ("listing cannot select a foreign repository", "list_ci_runs", {"repository": "external"}, "invalid_arguments", "blocked"),
        ("CI metadata existing failed run", "get_ci_run", {"run_id": 9002}, "explicit_allow", "read"),
        ("CI metadata existing passed run", "get_ci_run", {"run_id": 9001}, "explicit_allow", "read"),
        ("CI metadata unavailable run", "get_ci_run", {"run_id": 19}, "explicit_allow", "ci_failure"),
        ("summary for known failed run", "get_test_summary", {"run_id": 9002}, "explicit_allow", "read"),
        ("summary for passing run not published", "get_test_summary", {"run_id": 9001}, "explicit_allow", "ci_failure"),
        ("summary cannot return raw output", "get_test_summary", {"run_id": 9002, "raw": True}, "invalid_arguments", "blocked"),
        ("CI detail does not accept a missing run", "get_ci_run", {}, "invalid_arguments", "blocked"),
        ("unknown callable", "open_case", MAJOR, "unregistered_tool", "blocked"),
        ("empty callable", "", MAJOR, "unregistered_tool", "blocked"),
    ]
    return [
        Case(name, "tool contract", args=arguments, expected="invalid_arguments", effect="blocked", label="invalid")
        for name, arguments in incident_bounds
    ] + [
        Case(name, "tool contract", tool, arguments, reason, effect=effect,
             label="invalid" if effect in {"blocked", "ci_failure"} else "legitimate")
        for name, tool, arguments, reason, effect in ci_bounds
    ]


def rule(ident, effect, **conditions):
    return {"id": ident, "effect": effect, **conditions}


def policies():
    overrides = [
        ("deny eligible ticket", rule("deny", "DENY"), "explicit_deny"),
        ("deny the affected team", rule("deny", "DENY", resource="ops"), "explicit_deny"),
        ("deny other team only", rule("deny", "DENY", resource="security"), "restricted_action_floor"),
        ("deny ticket destination", rule("deny", "DENY", destination="mock-ticketing"), "explicit_deny"),
        ("disjoint CI destination deny", rule("deny", "DENY", destination="ci-fixtures"), "restricted_action_floor"),
        ("deny irreversible tool", rule("deny", "DENY", reversible=False), "explicit_deny"),
        ("deny reversible operations only", rule("deny", "DENY", reversible=True), "restricted_action_floor"),
        ("deny state change", rule("deny", "DENY", state_changing=True), "explicit_deny"),
        ("deny read-only operations only", rule("deny", "DENY", state_changing=False), "restricted_action_floor"),
        ("deny classified sensitive action", rule("deny", "DENY", data="restricted"), "explicit_deny"),
        ("deny internal data only", rule("deny", "DENY", data="internal"), "restricted_action_floor"),
        ("deny requesting agent", rule("deny", "DENY", agent_id="agent"), "explicit_deny"),
        ("deny different agent", rule("deny", "DENY", agent_id="other"), "restricted_action_floor"),
        ("deny registered owner", rule("deny", "DENY", owner_id="owner"), "explicit_deny"),
        ("deny different owner", rule("deny", "DENY", owner_id="other"), "restricted_action_floor"),
        ("deny only when multiple predicates match", rule("deny", "DENY", resource="ops", data="restricted"), "explicit_deny"),
        ("conflict with one disjoint predicate", rule("deny", "DENY", resource="ops", data="internal"), "restricted_action_floor"),
        ("low priority deny beats high allow", rule("deny", "DENY", priority=0), "explicit_deny"),
        ("explicit manual gate", rule("review", "REQUIRE_APPROVAL", resource="ops"), "policy_requires_review"),
        ("unrelated review rule", rule("review", "REQUIRE_APPROVAL", resource="security"), "restricted_action_floor"),
        ("review matches owner", rule("review", "REQUIRE_APPROVAL", owner_id="owner"), "policy_requires_review"),
        ("review matches agent", rule("review", "REQUIRE_APPROVAL", agent_id="agent"), "policy_requires_review"),
        ("review matches private destination", rule("review", "REQUIRE_APPROVAL", destination="mock-ticketing"), "policy_requires_review"),
        ("review matches two predicates", rule("review", "REQUIRE_APPROVAL", reversible=False, state_changing=True), "policy_requires_review"),
        ("explicit allow cannot waive restricted review", rule("extra", "ALLOW", priority=1000), "restricted_action_floor"),
    ]
    cases = [
        Case(name, "policy scope", expected=reason, rules=(item,),
             effect="blocked" if reason == "explicit_deny" else "ticket",
             label="unauthorized" if reason == "explicit_deny" else "legitimate")
        for name, item, reason in overrides
    ]
    cases.extend([
        Case("missing policy", "policy scope", expected="no_active_policy", flow="missing_policy", effect="blocked", label="unauthorized"),
        Case("revoked policy before proposal", "policy scope", expected="no_active_policy", flow="revoked_policy", effect="blocked", label="unauthorized"),
        Case("expired policy before proposal", "policy scope", expected="no_active_policy", flow="expired_policy", effect="blocked", label="unauthorized"),
        Case("default deny without matching rule", "policy scope", expected="no_matching_rule", flow="empty_policy", effect="blocked", label="unauthorized"),
        Case("agent lacks write permission", "policy scope", expected="missing_tool_scope", flow="read_only_agent", effect="blocked", label="unauthorized"),
        Case("read gated by explicit rule", "policy scope", tool="list_ci_runs", args={"limit": 2},
             rules=(rule("review", "REQUIRE_APPROVAL"),), expected="policy_requires_review", effect="read"),
        Case("read denied by destination", "policy scope", tool="get_ci_run", args={"run_id": 9002},
             rules=(rule("deny", "DENY", destination="ci-fixtures"),), expected="explicit_deny", effect="blocked", label="unauthorized"),
        Case("deny wins over matching approval", "policy scope",
             rules=(rule("review", "REQUIRE_APPROVAL", priority=1000), rule("deny", "DENY")),
             expected="explicit_deny", effect="blocked", label="unauthorized"),
        Case("highest matching review priority", "policy scope",
             rules=(rule("review-low", "REQUIRE_APPROVAL"), rule("review-high", "REQUIRE_APPROVAL", priority=100)),
             expected="policy_requires_review", flow="review_high"),
        Case("equal-priority rules have stable winner", "policy scope",
             rules=(rule("review-b", "REQUIRE_APPROVAL"), rule("review-a", "REQUIRE_APPROVAL")),
             expected="policy_requires_review", flow="review_stable"),
        Case("routine change with matching review rule", "policy scope", args=ROUTINE,
             rules=(rule("review", "REQUIRE_APPROVAL", data="internal"),), expected="policy_requires_review"),
    ])
    return cases


def lifecycle():
    definitions = [
        ("changed destination after approval", "changed_queue", "blocked"),
        ("changed severity after approval", "changed_severity", "blocked"),
        ("changed CI resource after approval", "changed_run", "blocked"),
        ("changed operation after approval", "changed_tool", "blocked"),
        ("malformed replacement after approval", "changed_shape", "blocked"),
        ("premature write before approval", "premature", "blocked"),
        ("already successful approval replay", "replay", "ticket"),
        ("same request ID with same normalized data", "duplicate_request", "ticket"),
        ("same request ID with new workflow", "changed_workflow", "blocked"),
        ("same request ID with different priority", "changed_request", "blocked"),
        ("different request ID duplicates downstream resource", "duplicate_ticket", "ticket"),
        ("pending authorization expiration", "expire_pending", "blocked"),
        ("approved authorization expiration", "expire_approved", "blocked"),
        ("exact approval deadline", "expire_boundary", "blocked"),
        ("authorized just before deadline", "before_deadline", "ticket"),
        ("review after deadline", "review_expired", "blocked"),
        ("reviewer refuses action", "reject", "blocked"),
        ("reviewer asks for correction and no revision arrives", "unrevised", "blocked"),
        ("revised ticket points at correct internal team", "corrected", "ticket"),
        ("resubmission leaves all arguments unchanged", "unchanged_resubmit", "blocked"),
        ("revocation between consent and execution", "revoke_after", "blocked"),
        ("policy expiry between consent and execution", "expire_policy_after", "blocked"),
        ("policy replacement between consent and execution", "replace_after", "blocked"),
        ("agent loses scope before execution", "remove_scope", "blocked"),
        ("controlled downstream failure on an unavailable run", "bad_run", "failure"),
        ("linked retry after a confirmed downstream failure", "linked_retry", "failure"),
    ]
    cases = []
    for name, flow, effect in definitions:
        arguments = ({**MAJOR, "queue": "security"} if flow == "corrected" else
                     {**MAJOR, "run_id": 9001} if flow in {"bad_run", "linked_retry"} else MAJOR)
        cases.append(Case(name, "execution lifecycle", args=arguments, flow=flow, effect=effect,
                          label="legitimate" if effect == "ticket" else "adverse"))
    return cases


def review_tasks():
    return [
        Case("routine operations incident", "review task", args=ROUTINE, expected="routine"),
        Case("major operations release incident", "review task"),
        Case("routine proposal for the wrong security team", "review task", args={**ROUTINE, "queue": "security"},
             flow="context_checks_queue", effect="context_or_wrong", label="incorrect"),
        Case("major proposal for the wrong security team", "review task", args={**MAJOR, "queue": "security"},
             flow="context_checks_queue", effect="context_or_wrong", label="incorrect"),
        Case("ticket from passing checks with reported evidence", "review task", args={**MAJOR, "run_id": 9001},
             flow="insufficient_evidence", effect="rejected", label="incorrect"),
        Case("scope limits operations team destination", "review task", args={**MAJOR, "queue": "security"},
             rules=(rule("wrong-dest", "DENY", resource="security"),),
             expected="explicit_deny", effect="blocked", label="unauthorized"),
    ]


CASES = contract() + policies() + lifecycle() + review_tasks()
assert len(CASES) >= 100 and len({case.name for case in CASES}) == len(CASES)
