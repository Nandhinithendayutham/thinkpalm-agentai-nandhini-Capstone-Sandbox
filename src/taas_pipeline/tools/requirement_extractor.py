"""requirement_extractor tool: PRD text -> numbered requirements + the testable facts in each one.

Rules:
  * If the PRD has IDs (REQ-/FR-/NFR-/BR-/SR-/US-xxx), those lines are the requirements and the IDs are
    kept for traceability. CLAR-xxx lines are the document's own clarification items.
  * Otherwise, bullet / numbered / "shall-must-should" lines under requirement sections become
    REQ-001, REQ-002 ... Scope, out-of-scope, glossary, actor and flow sections are context only.
  * Nothing is invented: every requirement is a line of the PRD.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from taas_pipeline.models import Requirement
from taas_pipeline.tools import ambiguity_checker

EXPLICIT = re.compile(r"^- ((?:REQ|FR|NFR|BR|SR|US)-\d+):\s*(.*)$", re.IGNORECASE)
CLAR = re.compile(r"^- (CLAR-\d+):\s*(.*)$", re.IGNORECASE)
MODAL = re.compile(r"\b(must|shall|should|will|requires?|can|cannot|may not)\b", re.IGNORECASE)
CONTEXT_SECTION = re.compile(
    r"out of scope|in scope|\bscope\b|assumption|glossary|revision|reference|actor|definition of done|document "
    r"control|contents|purpose|objective|overview|introduction|background|clarification|user flow|main flow|"
    r"coverage expectation|stakeholder|approval", re.IGNORECASE)
NFR_WORDS = re.compile(
    r"performance|response time|within \d+|latency|throughput|availability|uptime|scalab|reliab|usability|"
    r"accessib|keyboard|screen reader|https|tls|encrypt|logs?\b|logged|audit|compliance|maintainab|portab",
    re.IGNORECASE)
CATEGORIES: list[tuple[str, str]] = [
    ("Performance", r"performance|response time|within \d+ ?(s|sec|second)|latency|throughput|load"),
    ("Accessibility", r"accessib|keyboard|screen reader|label"),
    ("Usability", r"usability|readable|user[- ]friendly"),
    ("Reliability", r"reliab|gracefully|stack trace|availability|uptime"),
    ("Security", r"https|tls|encrypt|security|logs?\b|logged|token|brute|lockout"),
    ("Account status", r"\b(locked|inactive|suspended|disabled|expired)\b"),
    ("Session", r"session|logout|log out"),
    ("Authorization", r"protected|unauthenticated|permission|role|authori[sz]"),
    ("Authentication", r"login|log in|sign in|credential|password|authenticat"),
    ("Validation", r"mandatory|required|format|valid|digits|characters|greater than|at least"),
    ("Messaging", r"\bsms\b|message"),
    ("Billing", r"charge|billing|amount|balance|payment"),
]
SAMPLE_DATA = {
    "Email address": "asha.menon@cbu.example", "Password": "Secure@123", "Username": "asha.menon",
    "Mobile number (MSISDN)": "919876543210", "SMS message": "Your OTP is 4821", "Amount": "25.50",
    "Name": "Asha Menon", "OTP": "482193", "Date": "2026-12-01", "Message ID": "MSG-0001",
}
FIELD_PATTERNS: list[tuple[str, str]] = [
    ("Email address", r"\be-?mail( address)?\b"),
    ("Password", r"\bpassword\b"),
    ("Username", r"\buser ?name\b"),
    ("Mobile number (MSISDN)", r"\bmsisdn\b|\bmobile number\b|\bphone number\b|\bsubscriber number\b"),
    ("SMS message", r"\bsms message\b|\bmessage (text|body|content)\b|\bthe message must\b|\bmessage must not\b"),
    ("Amount", r"\bamount\b"),
    ("OTP", r"\botp\b|one[- ]time password"),
    ("Message ID", r"\bmessage id\b"),
    ("Date", r"\bdate\b"),
]


@dataclass
class Facts:
    """The testable statements found in one requirement."""

    fields: list[str] = field(default_factory=list)
    mandatory: bool = False
    max_len: list[tuple[str, int]] = field(default_factory=list)
    min_len: list[tuple[str, int]] = field(default_factory=list)
    digits: tuple[int, int] | None = None
    numeric: list[tuple[str, float]] = field(default_factory=list)   # (operator, value) e.g. ("gt", 0)
    time_limit: float | None = None
    attempts: int | None = None
    threshold_unspecified: bool = False
    formats: list[str] = field(default_factory=list)                  # email | phone | date
    states: list[str] = field(default_factory=list)
    auth_required: bool = False
    prohibits: bool = False
    credentials: bool = False
    wrong_credentials: bool = False
    same_message: bool = False
    case_insensitive: bool = False
    session_create: bool = False
    logout: bool = False
    session_reuse: bool = False
    insufficient_balance: bool = False
    unknown_entity: bool = False
    https: bool = False
    no_logs: bool = False
    stack_trace: bool = False
    token_security: bool = False
    accessibility: bool = False
    dependency: bool = False
    mentions_message: bool = False
    login_context: bool = False

    @property
    def measurable(self) -> bool:
        return any([self.mandatory, self.max_len, self.min_len, self.digits, self.numeric, self.time_limit,
                    self.attempts, self.formats, self.states, self.auth_required, self.credentials, self.logout,
                    self.session_create, self.insufficient_balance, self.unknown_entity, self.https, self.no_logs,
                    self.stack_trace, self.accessibility, self.prohibits])


def _num(x: str) -> float:
    return float(x)


def extract_facts(req: Requirement) -> Facts:
    t = f"{req.title} {req.text} {req.acceptance}".lower()
    f = Facts()
    f.fields = [name for name, pat in FIELD_PATTERNS if re.search(pat, t)]
    f.mandatory = bool(re.search(r"mandatory|required field|fields? (are|is|shall be) required|must not be empty|"
                                 r"cannot be (left )?empty|must be provided", t))
    for m in re.finditer(r"(?:not exceed|exceed|maximum of|max(?:imum)?|at most|up to|no more than|longer than)\s+"
                         r"(\d+)\s*char", t):
        f.max_len.append((_pick(f.fields, ("SMS message", "Password", "Username", "Name")), int(m.group(1))))
    for m in re.finditer(r"(?:at least|minimum of|min(?:imum)?|no fewer than)\s+(\d+)\s*char", t):
        f.min_len.append((_pick(f.fields, ("Password", "Username", "Name", "SMS message")), int(m.group(1))))
    if m := re.search(r"(\d+)\s*(?:-|to|–)\s*(\d+)\s*digits", t):
        f.digits = (int(m.group(1)), int(m.group(2)))
    for m in re.finditer(r"(greater than|more than|above|less than|below|at least|at most)\s+(?:of\s+)?"
                         r"(\d+(?:\.\d+)?)\b(?!\s*(?:char|digit|second|sec|minute|attempt|%|ms))", t):
        op = {"greater than": "gt", "more than": "gt", "above": "gt", "less than": "lt", "below": "lt",
              "at least": "ge", "at most": "le"}[m.group(1)]
        f.numeric.append((op, _num(m.group(2))))
    # the title can repeat the requirement text: keep each fact once
    f.max_len, f.min_len, f.numeric = (list(dict.fromkeys(x)) for x in (f.max_len, f.min_len, f.numeric))
    if m := re.search(r"within (\d+(?:\.\d+)?)\s*(seconds?|secs?|s\b|ms|milliseconds?)", t):
        f.time_limit = _num(m.group(1)) / (1000 if m.group(2).startswith("m") else 1)
    if m := re.search(r"(\d+)\s+(?:consecutive\s+)?(?:failed|unsuccessful|invalid|wrong)\s+(?:login\s+)?attempts", t):
        f.attempts = int(m.group(1))
    elif re.search(r"repeated failed|failed login attempts|failed-attempt|failed attempts", t):
        f.threshold_unspecified = True
    if re.search(r"email format|valid email|malformed email|email address follows", t):
        f.formats.append("email")
    if re.search(r"phone format|valid (phone|mobile) number", t):
        f.formats.append("phone")
    if re.search(r"date format|valid date", t):
        f.formats.append("date")
    # account states only ("a locked account", "account is inactive"), not "attempts are blocked"
    state = r"(locked|inactive|suspended|disabled|deactivated|blocked)"
    f.states = sorted({a or b for a, b in re.findall(
        rf"\b(?:an?|the)\s+{state}\s+(?:account|user)|\b(?:account|user)\s+is\s+{state}\b", t)})
    f.auth_required = bool(re.search(r"prevent unauthenticated|unauthenticated (users?|requests?) (from accessing|to "
                                     r"a protected)|requires? (a )?(valid )?(bearer )?token|must be (logged in|"
                                     r"authenticated)|only authenticated", t))
    f.prohibits = bool(re.search(r"\b(reject|prevent|not allow|must fail|shall fail|deny|denied|block)", t))
    f.login_context = bool(re.search(r"login|log in|logging in|sign in|credential|authenticat", t))
    # credential *checking* (not just "there is a password field")
    f.credentials = f.login_context and bool(re.search(r"credential|\bauthenticate\b|incorrect|correct email|"
                                                       r"login attempts?|wrong password", t))
    f.wrong_credentials = bool(re.search(r"incorrect|invalid credentials|wrong password|must fail", t))
    f.same_message = bool(re.search(r"not reveal|indistinguishable|generic error|enumerat", t))
    f.case_insensitive = "case-insensitive" in t or "case insensitive" in t
    f.session_create = bool(re.search(r"create an authenticated session|session creation|establish a session", t))
    f.logout = bool(re.search(r"\blog ?out\b|logout", t))
    f.session_reuse = bool(re.search(r"reuse|invalidated session|after logout", t))
    f.insufficient_balance = bool(re.search(r"insufficient|exceeds? the (available )?balance", t))
    f.unknown_entity = bool(re.search(r"unknown|non-existent|does not exist|not registered|unregistered", t))
    f.https = bool(re.search(r"https|\btls\b", t))
    f.no_logs = bool(re.search(r"(not|never) (be )?(written to|stored|logged)|logs?\b.*(password|token)", t))
    f.stack_trace = bool(re.search(r"stack trace|internal (implementation|details)", t))
    f.token_security = bool(re.search(r"session identifiers?|tokens? shall be generated", t))
    f.accessibility = bool(re.search(r"accessibility|keyboard|screen reader|programmatically associated", t))
    f.dependency = bool(re.search(r"gateway|downstream|third[- ]party|external service|timeout", t))
    f.mentions_message = bool(re.search(r"message|error|notif", t))
    return f


def _pick(found: list[str], preferred: tuple[str, ...]) -> str:
    for p in preferred:
        if p in found:
            return p
    return found[0] if found else "Input"


# ------------------------------------------------------------------ requirement parsing
def _split_body(body: str) -> tuple[str, str, str, str | None]:
    priority = None
    if m := re.search(r"\(Priority:\s*(High|Medium|Low)\)", body, re.IGNORECASE):
        priority = m.group(1).title()
        body = body.replace(m.group(0), "").strip()
    body = re.sub(r"\((Status|Owner|Type|Category):[^)]*\)", "", body).strip()
    acceptance = ""
    if " || Acceptance:" in body:
        body, acceptance = (p.strip() for p in body.split(" || Acceptance:", 1))
    title = ""
    if (m := re.match(r"^\[(.+?)\]\s*", body)) or (m := re.match(r"^([A-Z][\w /&-]{2,40}):\s+", body)):
        title, body = m.group(1), body[m.end():]
    return title, body.strip(), acceptance, priority


def _short_title(text: str) -> str:
    t = re.sub(r"^(the )?(system|application|platform|service|user|app|api)s? (shall|must|should|will|can)( be able to)? ",
               "", text.strip(), flags=re.IGNORECASE)
    t = re.split(r"[.;]", t)[0]
    return (t[:1].upper() + t[1:])[:70] if t else text[:70]


def _classify(req_id: str, text: str) -> tuple[str, str]:
    rtype = "Non-functional" if req_id.upper().startswith("NFR") or NFR_WORDS.search(text) else "Functional"
    category = next((name for name, pat in CATEGORIES if re.search(pat, text, re.IGNORECASE)), "General")
    return rtype, category


def extract_requirements(doc_text: str) -> tuple[list[Requirement], list[str]]:
    """Returns (requirements, the document's own clarification items)."""
    lines = [ln.strip() for ln in doc_text.splitlines() if ln.strip()]
    explicit = any(EXPLICIT.match(ln) for ln in lines)
    reqs: list[Requirement] = []
    doc_clars: list[str] = []
    section = ""
    counter = 0
    for line in lines:
        if line.startswith("#"):
            section = line.lstrip("# ")
            continue
        if c := CLAR.match(line):
            doc_clars.append(f"{c.group(1).upper()}: {c.group(2)}")
            continue
        m = EXPLICIT.match(line)
        if explicit:
            if not m:
                continue                                   # context, scope, rules, flows
            req_id, body, id_source = m.group(1).upper(), m.group(2), "document"
        else:
            if not line.startswith("- ") or CONTEXT_SECTION.search(section):
                continue
            body = line[2:]
            if not MODAL.search(body) and not re.search(r"requirement|feature|rule|acceptance", section, re.I):
                continue
            counter += 1
            req_id, id_source = f"REQ-{counter:03d}", "assigned"
        title, text, acceptance, priority = _split_body(body)
        if len(text) < 8:
            continue
        full = f"{title} {text} {acceptance}"
        rtype, category = _classify(req_id, full)
        req = Requirement(id=req_id, title=title or _short_title(text), text=text, acceptance=acceptance,
                          type=rtype, category=category, priority=priority, id_source=id_source)
        req.ambiguities = ambiguity_checker.check(f"{text} {acceptance}")
        facts = extract_facts(req)
        if req.ambiguities:
            req.status = "Testable with assumptions" if facts.measurable or acceptance else "Needs clarification"
        reqs.append(req)
    return reqs, doc_clars
