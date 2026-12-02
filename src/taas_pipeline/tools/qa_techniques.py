"""qa_techniques tool: the test scenarios a requirement needs, derived with standard QA techniques.

Techniques: equivalence partitioning (positive / negative classes), boundary value analysis,
input validation, error guessing (error handling) and security testing.

Each Expectation is specific to the requirement (it names the field, the limit and the values), so a
coverage gap built from it is never generic. `literal=True` marks scenarios the PRD states directly:
Agent 1 always covers those in its first pass. The rest are the QA-technique scenarios Agent 2 checks
for. Agent 1 also adopts them up front once long-term memory shows Agent 2 keeps finding them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from taas_pipeline.models import GapCategory, Priority, Requirement, TestType
from taas_pipeline.tools.requirement_extractor import SAMPLE_DATA, Facts

TECHNIQUE_OF: dict[str, str] = {
    "Missing positive": "positive control cases",
    "Missing negative": "negative equivalence classes",
    "Missing boundary": "boundary value analysis",
    "Missing validation": "per-field input validation",
    "Missing error handling": "error-message and failure handling checks",
    "Missing security": "security checks",
}


@dataclass
class Expectation:
    key: str
    category: GapCategory
    test_type: TestType
    title: str
    scenario: str
    expected: str
    reason: str
    data: dict[str, str] = field(default_factory=dict)
    literal: bool = False
    priority: Priority = "Medium"
    steps: list[str] = field(default_factory=list)          # custom steps (multi-step or inspection tests)
    preconditions: list[str] = field(default_factory=list)  # custom preconditions
    marker: str = ""                                          # regex that finds an equivalent test case by text
    assumption: str = ""                                      # value the PRD does not state
    enhances: str = ""                                        # key of an existing scenario this check extends


ERROR_MESSAGE_CHECK = ("The error message names the problem in user language, is shown next to the field/action, "
                       "and nothing is saved, charged or signed in.")


def prd_context(requirements: list[Requirement]) -> set[str]:
    """Facts about the whole PRD that decide where once-per-PRD scenarios belong. Both agents start every
    pass with this set, so they always assign the same scenario to the same requirement."""
    from taas_pipeline.tools.requirement_extractor import extract_facts

    ctx: set[str] = set()
    for r in requirements:
        if r.status != "Needs clarification" and extract_facts(r).session_reuse:
            ctx.add("prd:session_reuse")
    return ctx


def long_text(n: int) -> str:
    return f"'a' x {n} ({n} chars)"


def fmt(x: float) -> str:
    return f"{x:g}"


def _snippet(req: Requirement, pattern: str) -> str:
    text = f"{req.text} {req.acceptance}"
    m = re.search(rf"[^.]*({pattern})[^.]*", text, re.IGNORECASE)
    return (m.group(0).strip() if m else req.text)[:140]


def _valid(facts: Facts) -> dict[str, str]:
    fields = list(facts.fields)
    if facts.credentials or facts.states or facts.logout or facts.session_create:
        for f in ("Email address", "Password"):
            if f not in fields:
                fields.append(f)
    return {f: SAMPLE_DATA.get(f, "valid value") for f in fields if f in SAMPLE_DATA}


def expectations(req: Requirement, facts: Facts, global_seen: set[str] | None = None) -> list[Expectation]:
    """All scenarios this requirement needs. global_seen de-duplicates checks that apply once per PRD
    (e.g. injection testing of the login form) so they are not repeated for every login requirement."""
    seen = global_seen if global_seen is not None else set()
    out: list[Expectation] = []
    valid = _valid(facts)
    rid, feat = req.id, req.title
    outcome = req.acceptance or req.text

    def once(key: str) -> bool:
        if key in seen:
            return False
        seen.add(key)
        return True

    # ---- positive / main scenario (equivalence partitioning: valid class)
    # Requirements with their own specific scenarios (logout, lockout, HTTPS ...) get those instead.
    special = (facts.prohibits or facts.attempts or facts.threshold_unspecified or facts.https or facts.no_logs
               or facts.accessibility or facts.time_limit or facts.stack_trace or facts.token_security
               or facts.session_reuse or facts.auth_required or facts.logout or facts.session_create)
    if not special:
        out.append(Expectation(
            key=f"{rid}:pos", category="Missing positive", test_type="Positive",
            title=f"{feat} - valid input is accepted" if valid else f"{feat} works as specified",
            scenario=f"{feat} with valid data" if valid else f"Check: {req.text[:90]}",
            data=valid, expected=outcome, literal=True, priority="High",
            reason=f"{rid} describes the expected behaviour but no test confirms it with valid data.",
            marker="positive"))
    has_specific_negative = (facts.credentials or facts.states or facts.insufficient_balance or facts.auth_required
                             or facts.unknown_entity or facts.session_reuse or facts.mandatory or facts.formats
                             or facts.max_len or facts.min_len or facts.digits or facts.numeric or facts.attempts
                             or facts.threshold_unspecified or facts.stack_trace)
    if facts.prohibits and not has_specific_negative:
        out.append(Expectation(
            key=f"{rid}:neg-main", category="Missing negative", test_type="Negative",
            title=f"{feat} - prohibited action is rejected", scenario=f"Attempt what {rid} prohibits",
            data=valid, expected=f"The action is rejected. {outcome}", literal=True, priority="High",
            reason=f"{rid} says: \"{_snippet(req, 'reject|prevent|not allow|fail|deny')}\"."))

    # ---- mandatory fields (validation)
    if facts.mandatory:
        fields = [f for f in valid if f in facts.fields] or list(valid)
        out.append(Expectation(
            key=f"{rid}:val-empty-all", category="Missing validation", test_type="Validation",
            title="All mandatory fields left empty", scenario="Submit with every mandatory field empty",
            data={f: "(empty)" for f in fields}, literal=True, priority="Medium",
            expected="Submission is rejected; a validation message is shown for each mandatory field.",
            reason=f"{rid} makes {', '.join(fields)} mandatory."))
        for f in fields:
            out.append(Expectation(
                key=f"{rid}:val-empty-{f}", category="Missing validation", test_type="Validation",
                title=f"{f} empty, other fields valid", scenario=f"Submit with only {f} empty",
                data={**valid, f: "(empty)"}, priority="Medium",
                expected=f"Submission is rejected with a validation message for {f}; nothing is processed.",
                reason=f"{rid} makes {f} mandatory, but only the all-empty case is tested; each field must be "
                       f"validated on its own (one empty field must not pass because another is filled).",
                marker=rf"{re.escape(f)}: \(empty\)"))
            out.append(Expectation(
                key=f"{rid}:val-blank-{f}", category="Missing validation", test_type="Validation",
                title=f"{f} contains only spaces", scenario=f"Submit with {f} = '   ' (whitespace only)",
                data={**valid, f: "'   ' (3 spaces)"}, priority="Low",
                expected=f"Treated as empty: rejected with the {f} validation message.",
                reason=f"{rid} makes {f} mandatory; whitespace-only input is the classic way to bypass a "
                       f"'not empty' check.",
                marker=r"3 spaces"))

    # ---- length limits (boundary value analysis)
    for f, n in facts.max_len:
        cases = [(n + 1, False, True), (n, True, False), (n - 1, True, False)]
        for length, accepted, literal in cases:
            verdict = "accepted" if accepted else "rejected with a length validation message"
            out.append(Expectation(
                key=f"{rid}:len-max-{n}-{length}", category="Missing boundary", test_type="Boundary",
                title=f"{f} with {length} characters is {'accepted' if accepted else 'rejected'}",
                scenario=f"{f} of exactly {length} characters (limit {n})",
                data={**valid, f: long_text(length)}, literal=literal, priority="Medium",
                expected=f"{f} of {length} characters is {verdict}.",
                reason=f"{rid} limits {f} to {n} characters; boundary analysis needs {n - 1}, {n} (on the limit, "
                       f"accepted) and {n + 1} (rejected). {length} characters is not tested.",
                marker=rf"\({length} chars\)"))
    for f, n in facts.min_len:
        for length, accepted, literal in ((n - 1, False, True), (n, True, False)):
            out.append(Expectation(
                key=f"{rid}:len-min-{n}-{length}", category="Missing boundary", test_type="Boundary",
                title=f"{f} with {length} characters is {'accepted' if accepted else 'rejected'}",
                scenario=f"{f} of exactly {length} characters (minimum {n})",
                data={**valid, f: long_text(length)}, literal=literal, priority="Medium",
                expected=f"{f} of {length} characters is {'accepted' if accepted else 'rejected'}.",
                reason=f"{rid} requires at least {n} characters; {length} characters is the boundary on the "
                       f"{'valid' if accepted else 'invalid'} side and is not tested.",
                marker=rf"\({length} chars\)"))
    if facts.digits:
        lo, hi = facts.digits
        f = "Mobile number (MSISDN)"
        for digits, accepted, literal in ((lo - 1, False, True), (lo, True, False), (hi, True, False),
                                          (hi + 1, False, False)):
            value = ("91" + "9" * (digits - 2))[:digits]
            out.append(Expectation(
                key=f"{rid}:digits-{digits}", category="Missing boundary", test_type="Boundary",
                title=f"{f} with {digits} digits is {'accepted' if accepted else 'rejected'}",
                scenario=f"{f} with exactly {digits} digits (allowed {lo}-{hi})",
                data={**valid, f: f"{value} ({digits} digits)"}, literal=literal, priority="Medium",
                expected=f"{'Accepted' if accepted else 'Rejected with a format validation message'}.",
                reason=f"{rid} allows {lo} to {hi} digits; {digits} digits is a boundary and is not tested.",
                marker=rf"\({digits} digits\)"))
        out.append(Expectation(
            key=f"{rid}:digits-letters", category="Missing validation", test_type="Validation",
            title=f"{f} containing letters is rejected", scenario=f"{f} = 9198765432AB",
            data={**valid, f: "9198765432AB"}, priority="Medium",
            expected="Rejected with a format validation message.",
            reason=f"{rid} requires digits only; a non-numeric value is a separate invalid class.",
            marker=r"9198765432AB"))

    # ---- numeric limits (boundary value analysis)
    num_field = "Amount" if "Amount" in facts.fields else (facts.fields[0] if facts.fields else "Value")
    step = 0.01 if num_field == "Amount" else 1
    for op, x in facts.numeric:
        cases = {"gt": [(x, False, True), (x + step, True, False), (-10.0, False, False)],
                 "ge": [(x - step, False, True), (x, True, False)],
                 "lt": [(x, False, True), (x - step, True, False)],
                 "le": [(x + step, False, True), (x, True, False)]}[op]
        symbol = {"gt": ">", "ge": ">=", "lt": "<", "le": "<="}[op]
        for value, accepted, literal in cases:
            if value == -10.0 and x < 0:
                continue
            kind = "the first valid value" if accepted else "an invalid boundary / class"
            out.append(Expectation(
                key=f"{rid}:num-{op}-{fmt(x)}-{fmt(value)}", category="Missing boundary", test_type="Boundary",
                title=f"{num_field} = {fmt(value)} is {'accepted' if accepted else 'rejected'}",
                scenario=f"{num_field} = {fmt(value)} (rule: {num_field} {symbol} {fmt(x)})",
                data={**valid, num_field: fmt(value)}, literal=literal, priority="Medium",
                expected="Accepted." if accepted else "Rejected with a validation message; nothing is processed.",
                reason=f"{rid} requires {num_field} {symbol} {fmt(x)}; {fmt(value)} is {kind} and is not tested.",
                marker=rf"{re.escape(num_field)}: {re.escape(fmt(value))}(?!\d)"))

    # ---- formats (validation)
    if "email" in facts.formats:
        for key, value, label, literal in (("noat", "asha.menon.cbu.example", "without @", True),
                                           ("nodomain", "asha.menon@", "without domain", False),
                                           ("spaces", "asha menon@cbu.example", "with a space", False)):
            out.append(Expectation(
                key=f"{rid}:fmt-email-{key}", category="Missing validation", test_type="Validation",
                title=f"Email {label} is rejected", scenario=f"Email address {label}: {value}",
                data={**valid, "Email address": value}, literal=literal, priority="Medium",
                expected="Rejected with an email-format validation message before authentication is attempted.",
                reason=f"{rid} requires a valid email format; '{label}' is a distinct invalid format class.",
                marker=re.escape(value)))

    # ---- states, credentials (negative classes)
    for s in facts.states:
        out.append(Expectation(
            key=f"{rid}:state-{s}", category="Missing negative", test_type="Negative",
            title=f"{s.title()} account cannot log in",
            scenario=f"Log in with {'an' if s[0] in 'aeiou' else 'a'} {s} account and the correct password",
            data={**valid, "Email address": f"{s}.user@cbu.example"}, literal=True, priority="High",
            preconditions=[f"Account {s}.user@cbu.example exists with status {s.upper()}"],
            expected="Login is rejected with an account-status message; no session is created.",
            reason=f"{rid} says a {s} account must not log in."))
    if facts.credentials and (facts.wrong_credentials or facts.same_message):
        out.append(Expectation(
            key=f"{rid}:cred-wrong-password", category="Missing negative", test_type="Negative",
            title="Correct email with wrong password is rejected", scenario="Registered email, wrong password",
            data={**valid, "Password": "Wrong@999"}, literal=True, priority="High",
            expected="Login is rejected with a generic error message; user stays signed out.",
            reason=f"{rid} requires incorrect credentials to be rejected.", marker="Wrong@999"))
        out.append(Expectation(
            key=f"{rid}:cred-unknown-user", category="Missing negative", test_type="Negative",
            title="Unregistered email is rejected", scenario="Email that has no account, any password",
            data={**valid, "Email address": "nobody@cbu.example"}, priority="High",
            expected="Login is rejected with the same generic error message; user stays signed out.",
            reason=f"{rid} covers an incorrect email OR password, but only the wrong-password class is tested; "
                   f"an unregistered email is a separate invalid class.", marker="nobody@"))
    if facts.same_message:
        out.append(Expectation(
            key=f"{rid}:cred-same-message", category="Missing security", test_type="Security",
            title="Wrong password and unknown email give an identical message",
            scenario="Compare the error for a wrong password with the error for an unregistered email",
            data={"Attempt 1": "asha.menon@cbu.example / Wrong@999", "Attempt 2": "nobody@cbu.example / Wrong@999"},
            literal=True, priority="High",
            steps=["Open the login page", "Log in with asha.menon@cbu.example / Wrong@999 and note the message",
                   "Log in with nobody@cbu.example / Wrong@999 and note the message", "Compare both messages"],
            expected="Both attempts show exactly the same message, so the response does not reveal whether the "
                     "email is registered.",
            reason=f"{rid} says the message must not reveal whether the email exists (account enumeration)."))
    if facts.case_insensitive:
        out.append(Expectation(
            key=f"{rid}:cred-case", category="Missing positive", test_type="Positive",
            title="Email in different letter case logs in", scenario="ASHA.MENON@CBU.EXAMPLE + correct password",
            data={**valid, "Email address": "ASHA.MENON@CBU.EXAMPLE"}, literal=True, priority="Medium",
            expected="Login succeeds (email matching is case-insensitive).",
            reason=f"{rid} states email matching is case-insensitive."))

    # ---- lockout threshold (boundary)
    if facts.attempts or facts.threshold_unspecified:
        n = facts.attempts or 5
        assumed = "" if facts.attempts else ("The PRD does not state the threshold; 5 attempts is assumed until the "
                                             "product owner confirms it.")
        out.append(Expectation(
            key=f"{rid}:lock-at", category="Missing security", test_type="Security", assumption=assumed,
            title=f"Login restricted after {n} failed attempts",
            scenario=f"{n} consecutive wrong passwords, then one more attempt",
            data={"Email address": "asha.menon@cbu.example", "Wrong password": "Wrong@999", "Failed attempts": str(n)},
            steps=["Open the login page", f"Log in with a wrong password {n} times in a row",
                   "Attempt to log in again (even with the correct password)"],
            literal=True, priority="High",
            expected="Further attempts are temporarily restricted; the user is told to try later or contact support.",
            reason=f"{rid} requires protection against repeated failed attempts."))
        out.append(Expectation(
            key=f"{rid}:lock-below", category="Missing boundary", test_type="Boundary",
            title=f"{n - 1} failed attempts do not restrict the account",
            scenario=f"{n - 1} wrong passwords, then the correct password",
            data={"Email address": "asha.menon@cbu.example", "Failed attempts": str(n - 1)},
            steps=["Open the login page", f"Log in with a wrong password {n - 1} times",
                   "Log in with the correct password"], priority="Medium", assumption=assumed,
            expected="Login succeeds: the restriction starts only at the threshold, and the counter resets.",
            reason=f"{rid} sets a threshold; the value just below it ({n - 1}) must still allow login, otherwise "
                   f"users are locked out early.", marker=rf"Failed attempts: {n - 1}\b"))

    # ---- session / authorization
    if facts.session_create:
        out.append(Expectation(
            key=f"{rid}:session-access", category="Missing positive", test_type="Positive",
            title="Session from login gives access to a protected page", scenario="Log in, then open a protected page",
            data=valid, literal=True, priority="High",
            steps=["Log in with valid credentials", "Open a protected page (e.g. profile) in the same session"],
            expected="Protected page loads while the session is valid.", reason=f"{rid} requires session creation."))
    if facts.auth_required:
        out.append(Expectation(
            key=f"{rid}:auth-none", category="Missing negative", test_type="Negative",
            title="Protected resource without a session is refused", scenario="Open a protected page while signed out",
            data={"Session": "(none)"}, literal=True, priority="High",
            preconditions=["User is not signed in"], steps=["Open a protected page URL directly without signing in"],
            expected=outcome, reason=f"{rid} prevents unauthenticated access."))
        if once("auth-invalid-token"):
            out.append(Expectation(
                key=f"{rid}:auth-invalid-token", category="Missing security", test_type="Security",
                title="Tampered or expired session token is refused",
                scenario="Open a protected page with a modified / expired session token",
                data={"Session": "tampered token (last 4 characters changed)"}, priority="High",
                steps=["Log in and copy the session token", "Change the last 4 characters of the token",
                       "Open a protected page with the modified token"],
                expected="Access is refused exactly as for a missing session.",
                reason=f"{rid} only tests a missing session; a forged or expired token is the realistic attack.",
                marker=r"tampered|expired"))
    if facts.logout and not facts.session_reuse:
        out.append(Expectation(
            key=f"{rid}:logout-ok", category="Missing positive", test_type="Positive",
            title="Signed-in user can log out", scenario="Log in, then log out", data=valid,
            literal=True, priority="High",
            steps=["Log in with valid credentials", "Select Logout"],
            expected="Session ends and the user is returned to the login or landing page.",
            reason=f"{rid} provides a logout action but no test signs a user out successfully."))
    # Session reuse after logout: owned by the requirement that states it, otherwise by the logout requirement.
    if facts.session_reuse or (facts.logout and "prd:session_reuse" not in seen):
        out.append(Expectation(
            key=f"{rid}:logout-reuse", category="Missing security", test_type="Security",
            title="Session cannot be reused after logout", scenario="Log out, then reuse the old session",
            data=valid, literal=facts.session_reuse, priority="High",
            steps=["Log in and note the session token", "Log out", "Open a protected page with the old session"],
            expected="Request is rejected or redirected to login: the old session is invalid.",
            reason=f"{rid} invalidates the session on logout; reuse of the old session is the security check "
                   f"that proves it.", marker=r"reuse"))

    # ---- domain negatives
    if facts.insufficient_balance:
        out.append(Expectation(
            key=f"{rid}:balance", category="Missing negative", test_type="Negative",
            title="Charge larger than the balance is rejected", scenario="Amount greater than available balance",
            data={**valid, "Amount": "100000"}, literal=True, priority="High",
            expected="Rejected with an insufficient-balance message; balance is unchanged.",
            reason=f"{rid} requires charges above the balance to be rejected."))
    if facts.unknown_entity and not facts.credentials:
        target = "Mobile number (MSISDN)" if "Mobile number (MSISDN)" in facts.fields or "SMS" in req.text else \
            "Message ID"
        value = "910000000000" if target.startswith("Mobile") else "MSG-DOESNOTEXIST"
        out.append(Expectation(
            key=f"{rid}:unknown", category="Missing negative", test_type="Negative",
            title=f"Unknown {target} is rejected", scenario=f"{target} that does not exist: {value}",
            data={**valid, target: value}, literal=True, priority="Medium",
            expected="Rejected with a not-found message.", reason=f"{rid} covers unknown {target}s."))

    # ---- non-functional
    if facts.time_limit:
        out.append(Expectation(
            key=f"{rid}:perf", category="Missing positive", test_type="Performance",
            title=f"Response within {fmt(facts.time_limit)} seconds", scenario="Measure response time of the operation",
            data={**valid, "Target": f"<= {fmt(facts.time_limit)} s"}, literal=True, priority="Medium",
            steps=["Perform the operation 20 times with valid data", "Record each response time",
                   "Compute the 95th percentile"],
            expected=f"95th percentile response time <= {fmt(facts.time_limit)} seconds.",
            reason=f"{rid} sets a response-time target."))
    if facts.https:
        out.append(Expectation(
            key=f"{rid}:https", category="Missing security", test_type="Security",
            title="Credentials are sent only over HTTPS", scenario="Inspect the login request transport",
            data={"Tool": "browser dev tools / proxy"}, literal=True, priority="High",
            steps=["Open the login page over http://", "Submit valid credentials", "Inspect the request in a proxy"],
            expected="HTTP is redirected to HTTPS before credentials are sent; no credential travels in clear text.",
            reason=f"{rid} requires HTTPS for credentials."))
    if facts.no_logs:
        out.append(Expectation(
            key=f"{rid}:no-logs", category="Missing security", test_type="Security",
            title="Passwords and tokens are not written to logs", scenario="Log in, then search application logs",
            data={**valid}, literal=True, priority="High",
            steps=["Log in successfully and once with a wrong password",
                   "Search the application logs for the password and the session token"],
            expected="Neither the password nor the token appears in any log entry.",
            reason=f"{rid} forbids logging passwords and tokens."))
    if facts.token_security:
        out.append(Expectation(
            key=f"{rid}:token-random", category="Missing security", test_type="Security",
            title="Session tokens are unpredictable and not exposed in URLs",
            scenario="Compare tokens from several logins", data=valid, literal=True, priority="High",
            steps=["Log in 5 times and collect the session tokens", "Compare the tokens; check URLs and page source"],
            expected="Every token is different and random-looking; no token appears in a URL or page source.",
            reason=f"{rid} requires securely generated, protected session tokens."))
    if facts.stack_trace:
        out.append(Expectation(
            key=f"{rid}:no-stack", category="Missing error handling", test_type="Error Handling",
            title="Malformed input does not expose internal details",
            scenario="Send malformed data (wrong types, broken JSON)", data={"Password": "12345 (number, not text)"},
            literal=True, priority="Medium",
            expected="A short user-facing error is shown; no stack trace, class names or file paths.",
            reason=f"{rid} forbids exposing stack traces or internal details."))
    if facts.accessibility:
        out.append(Expectation(
            key=f"{rid}:a11y", category="Missing positive", test_type="Accessibility",
            title="Login form is fully usable with keyboard and screen reader",
            scenario="Complete the form using only the keyboard", data={"Tool": "keyboard + NVDA screen reader"},
            literal=True, priority="Low",
            steps=["Tab through all controls", "Check each control's announced label", "Submit with Enter"],
            expected="Every control is reachable in a logical order, has a visible focus and an announced label.",
            reason=f"{rid} requires programmatic labels and keyboard use."))

    # ---- error handling (error guessing)
    rejections = [e for e in out if e.test_type in ("Negative", "Validation") or
                  (e.test_type == "Boundary" and "rejected" in e.title)]
    if rejections and facts.mentions_message:
        trigger = rejections[0]
        out.append(Expectation(
            key=f"{rid}:err-message", category="Missing error handling", test_type="Error Handling",
            title=f"Error message shown when: {trigger.title[0].lower()}{trigger.title[1:]}",
            scenario=f"Repeat '{trigger.scenario}' and check the exact message text, where it appears, and that "
                     f"nothing is saved or processed",
            data={**trigger.data}, priority="Medium", enhances=trigger.key, steps=list(trigger.steps),
            preconditions=list(trigger.preconditions), expected=ERROR_MESSAGE_CHECK,
            reason=f"{rid} expects a message on rejection (\"{_snippet(req, 'message|error')}\") but existing "
                   f"tests only check that the action is rejected, not what the user is told.",
            marker=r"error message names the problem"))
    if facts.dependency and once("err-dependency"):
        out.append(Expectation(
            key=f"{rid}:err-dependency", category="Missing error handling", test_type="Error Handling",
            title="Downstream service unavailable is handled", scenario="Simulate the downstream service timing out",
            data={**valid, "Downstream": "unavailable / timeout"}, priority="High",
            expected="A clear retry-later error is returned; the request is not lost or duplicated.",
            reason=f"{rid} depends on another service; its failure path is not tested."))

    # ---- security for credential input (once per PRD)
    if facts.credentials and once("sec-injection"):
        out.append(Expectation(
            key=f"{rid}:sec-injection", category="Missing security", test_type="Security",
            title="Injection strings in the login fields are rejected safely",
            scenario="Email = ' OR '1'='1 ; Password = <script>alert(1)</script>",
            data={"Email address": "' OR '1'='1", "Password": "<script>alert(1)</script>"}, priority="High",
            expected="Login fails with the normal validation/credential message; no error details, no script runs.",
            reason=f"{rid} accepts user-supplied credentials; SQL/script injection in these fields is the first "
                   f"security case for any login form and is not tested.", marker=r"OR '1'='1"))
    return out
