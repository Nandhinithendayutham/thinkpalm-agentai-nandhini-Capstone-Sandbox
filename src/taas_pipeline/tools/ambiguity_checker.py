"""ambiguity_checker tool: finds wording in a requirement that cannot be tested as written.

Every finding quotes the exact words and says what the product owner must answer, so a
clarification item is never generic ("requirement is unclear").
"""

from __future__ import annotations

import re

from taas_pipeline.models import Ambiguity

VAGUE_TERMS: list[tuple[str, str]] = [
    (r"\b(fast|quick(ly)?|slow|responsive|in a timely manner|promptly)\b",
     "Define a measurable response-time target (e.g. <= N seconds at the 95th percentile)."),
    (r"\b(user[- ]friendly|intuitive|easy to use|simple|convenient)\b",
     "Define measurable usability acceptance criteria (task success rate, steps, time)."),
    (r"\b(appropriate|suitable|proper|relevant)\b",
     "Specify the exact message text or behaviour expected."),
    (r"\b(clear|readable|understandable|meaningful)\b",
     "Specify the exact wording / format that counts as clear."),
    (r"\b(securely|robust|safely)\b",
     "Name the security control or standard (algorithm, token length, OWASP rule ...)."),
    (r"\b(gracefully)\b",
     "Specify the expected error response (status, message) instead of 'gracefully'."),
    (r"\bnormal (expected )?load\b|\bhigh load\b|\bmany users\b|\blarge number\b",
     "Quantify the load (concurrent users / requests per second)."),
    (r"\b(configur(ed|able) (threshold|limit|duration|value))\b|\bthreshold\b(?![^.]*\d)",
     "Specify the default value and allowed range of the threshold."),
    (r"\b(etc\.?|and so on|such as)\b", "The list is open-ended; give the complete list."),
    (r"\b(tbd|tbc|to be (decided|confirmed)|requires confirmation|needs confirmation|proposed)\b",
     "The value is not confirmed yet; get product-owner sign-off."),
    (r"\b(unless|if possible|where possible|as needed|as required)\b",
     "Condition is open; state exactly when it applies."),
]
OUTCOMES = r"(?:redirected|rejected|restricted|challenged|returned|displayed|locked|blocked|denied|shown)"
ALTERNATIVE = re.compile(rf"\b{OUTCOMES}\b[^.;]{{0,60}}?\bor\s+{OUTCOMES}\b")


def check(text: str) -> list[Ambiguity]:
    found: list[Ambiguity] = []
    seen: set[str] = set()
    lower = text.lower()
    for pattern, question in VAGUE_TERMS:
        for m in re.finditer(pattern, lower):
            term = m.group(0).strip()
            if term not in seen:
                seen.add(term)
                found.append(Ambiguity(term=term, question=question))
    # Two different outcomes joined by "or" -> the expected result is not decided.
    for m in ALTERNATIVE.finditer(lower):
        term = m.group(0)
        if term not in seen:
            seen.add(term)
            found.append(Ambiguity(term=term,
                                   question="The requirement allows two different outcomes; confirm which one is "
                                            "expected so the test has a single pass criterion."))
    return found
