"""test_case_builder tool (Agent 1): turns a scenario into a complete test case.

Every test case gets: ID, requirement ID, title, scenario, preconditions, steps, test data,
expected result, test type and priority (plus origin, technique and any assumption).
"""

from __future__ import annotations

import re

from taas_pipeline.models import Gap, Priority, Requirement, TestCase
from taas_pipeline.tools.qa_techniques import Expectation
from taas_pipeline.tools.requirement_extractor import Facts

LOWER = {"High": "Medium", "Medium": "Low", "Low": "Low"}


def tc_prefix(req_id: str) -> str:
    """REQ-004 -> TC-004, NFR-003 -> TC-NFR003, FR-12 -> TC-FR12."""
    m = re.match(r"^(REQ)-(\d+)$", req_id, re.IGNORECASE)
    return f"TC-{m.group(2)}" if m else "TC-" + req_id.replace("-", "").upper()


def next_id(req_id: str, existing: list[TestCase]) -> str:
    prefix = tc_prefix(req_id)
    used = [int(t.id.rsplit("-", 1)[1]) for t in existing if t.id.startswith(prefix + "-")
            and t.id.rsplit("-", 1)[1].isdigit()]
    return f"{prefix}-{(max(used) if used else 0) + 1:02d}"


def preconditions(req: Requirement, facts: Facts, exp: Expectation) -> list[str]:
    pre = list(exp.preconditions)
    signed_out = exp.data.get("Session") == "(none)"
    text = f"{req.title} {req.text}".lower()
    if facts.login_context or facts.credentials or facts.logout or facts.session_create or facts.auth_required:
        if not any("account" in p.lower() for p in pre):
            pre.append("Registered, active account asha.menon@cbu.example / Secure@123 exists")
        pre.append("User is signed out" if signed_out or not (facts.logout or facts.session_reuse)
                   else "User can sign in with valid credentials")
        if not signed_out and facts.login_context:
            pre.append("Login page is reachable in the test environment")
    elif "sms" in text or "message" in text:
        pre += ["Sender is authenticated with a valid API token", "Recipient subscriber 919876543210 exists"]
    elif re.search(r"charge|balance|billing|amount", text):
        pre += ["Prepaid subscriber 919876543210 exists with balance 500.00 INR",
                "Caller is authenticated with a valid API token"]
    else:
        pre.append(f"'{req.title}' is available in the test environment")
    return list(dict.fromkeys(pre))


def steps(req: Requirement, facts: Facts, exp: Expectation) -> list[str]:
    if exp.steps:
        return list(exp.steps)
    data = {k: v for k, v in exp.data.items() if k not in ("Target", "Tool", "Trigger", "Downstream", "Session")}
    if facts.login_context or facts.credentials:
        out = ["Open the login page"]
        out += [f"Enter {k}: {v}" for k, v in data.items()]
        out += ["Click Login", "Observe the response and the page shown"]
    else:
        out = [f"Open the '{req.title}' function"]
        out += [f"Set {k} = {v}" for k, v in data.items()]
        out += ["Submit", "Observe the response / message shown"]
    if "Downstream" in exp.data:
        out.insert(0, "Stop or stub the downstream service so it times out")
    return out


def priority(req: Requirement, exp: Expectation) -> Priority:
    if exp.test_type in ("Usability", "Accessibility"):
        return "Low"
    if exp.test_type == "Security":
        return "High"
    if exp.test_type == "Positive" and req.priority:
        return req.priority
    if req.priority == "Low" and exp.priority != "Low":
        return LOWER[exp.priority]
    return exp.priority


def build(req: Requirement, facts: Facts, exp: Expectation, existing: list[TestCase], origin: str) -> TestCase:
    assumption = exp.assumption
    if req.ambiguities and not assumption:
        terms = ", ".join(f"'{a.term}'" for a in req.ambiguities)
        assumption = f"PRD wording {terms} is not measurable; the expected result follows the PRD text until clarified."
    return TestCase(
        id=next_id(req.id, existing), req_id=req.id, title=exp.title, scenario=exp.scenario,
        preconditions=preconditions(req, facts, exp), steps=steps(req, facts, exp), test_data=dict(exp.data),
        expected_result=exp.expected, test_type=exp.test_type, priority=priority(req, exp), origin=origin,
        technique=exp.key, assumption=assumption,
    )


def build_from_gap(req: Requirement, gap: Gap, existing: list[TestCase]) -> TestCase:
    """Fallback when a gap has no catalogue technique (e.g. a gap Claude described in free text)."""
    test_type = {"Missing positive": "Positive", "Missing negative": "Negative", "Missing boundary": "Boundary",
                 "Missing validation": "Validation", "Missing error handling": "Error Handling",
                 "Missing security": "Security"}.get(gap.category, "Positive")
    return TestCase(
        id=next_id(req.id, existing), req_id=req.id, title=gap.missing_scenario[:90], scenario=gap.missing_scenario,
        preconditions=[f"'{req.title}' is available in the test environment"],
        steps=[f"Open the '{req.title}' function", f"Perform: {gap.missing_scenario}", "Observe the result"],
        test_data={}, expected_result=gap.suggested_coverage, test_type=test_type, priority=gap.priority,
        origin=f"Agent 1 - from {gap.id}", technique=gap.technique,
    )
