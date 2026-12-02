"""duplicate_detector tool (Agent 2): finds test cases that repeat each other.

* duplicate: same steps, same test data and same expected result
* overlap:   same steps and same test data, different expected result (two requirements checked by one
             execution) - better merged into one test case that verifies both expectations
"""

from __future__ import annotations

import re

from taas_pipeline.models import TestCase


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w@.' ]", " ", text.lower())).strip()


def signature(tc: TestCase) -> tuple[str, str]:
    steps = " | ".join(_norm(s) for s in tc.steps)
    data = " | ".join(f"{_norm(k)}={_norm(v)}" for k, v in sorted(tc.test_data.items()))
    return steps, data


def find(test_cases: list[TestCase]) -> list[tuple[TestCase, TestCase, str]]:
    """Returns (keep, duplicate, 'duplicate' | 'overlap'); the earlier test case is kept."""
    active = [t for t in test_cases if t.status == "Active"]
    seen: dict[tuple[str, str], TestCase] = {}
    found = []
    for tc in active:
        sig = signature(tc)
        if not sig[1]:                    # no test data: different inspection tests can share steps
            continue
        if sig in seen:
            keep = seen[sig]
            kind = "duplicate" if _norm(keep.expected_result) == _norm(tc.expected_result) else "overlap"
            found.append((keep, tc, kind))
        else:
            seen[sig] = tc
    return found
