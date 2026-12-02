"""Agent 2 - Coverage-Gap Analysis Agent.

Independently reviews the PRD requirements against Agent 1's test cases and reports specific gaps:
  * requirements with no test case
  * missing positive / negative / boundary / validation / error-handling / security scenarios
    (QA techniques: equivalence partitioning, boundary value analysis, error guessing, security testing)
  * duplicate or overlapping test cases
  * ambiguous requirements (quoted wording + the question for the product owner)

Each gap has a Gap ID, requirement ID, the missing scenario, the reason and the suggested coverage.
Long-term memory escalates clarifications that stayed unresolved across runs of the same PRD.
"""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import ValidationError

from taas_pipeline.agents.base import BaseAgent
from taas_pipeline.llm import LLMError
from taas_pipeline.models import Gap, Requirement, TestCase
from taas_pipeline.tools import duplicate_detector, qa_techniques, requirement_extractor
from taas_pipeline.tools.qa_techniques import Expectation
from taas_pipeline.tools.registry import Tool, schema

SYSTEM_PROMPT = """You are the Coverage-Gap Analysis Agent of a QA team. Independently compare the PRD requirements
with the test cases. Report only specific gaps: name the requirement, the exact missing scenario and values
(e.g. "message of exactly 160 characters"), why it is a gap (quote the requirement), and the test that should be
added. Categories: Uncovered requirement, Missing positive, Missing negative, Missing boundary, Missing validation,
Missing error handling, Missing security, Duplicate / overlap, Ambiguous requirement. Never report generic gaps
("add more tests"). Use the rule-based draft as evidence; you may confirm, remove or add gaps.
Call submit_gaps exactly once."""


def _tc_text(tc: TestCase) -> str:
    data = " ".join(f"{k}: {v}" for k, v in tc.test_data.items())
    return " ".join([tc.title, tc.scenario, data, *tc.steps, tc.expected_result])


def _covers(tc: TestCase, req_id: str) -> bool:
    """Active test cases tracing to the requirement. A merged test case still counts: its checks now run
    inside the test case it was merged into."""
    return tc.req_id == req_id or (tc.status == "Active" and req_id in tc.also_covers)


class CoverageGapAgent(BaseAgent):
    name = "CoverageGapAgent"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._counter = 0
        self._submitted: list[Gap] | None = None

    def _gap(self, round_no: int, **kw: Any) -> Gap:
        self._counter += 1
        return Gap(id=f"GAP-{self._counter:03d}", round=round_no, **kw)

    @staticmethod
    def matched(exp: Expectation, cases: list[TestCase]) -> bool:
        for tc in cases:
            if tc.technique == exp.key:
                return True
            if exp.marker == "positive":
                if tc.test_type == "Positive":
                    return True
            elif exp.marker and re.search(exp.marker, _tc_text(tc), re.IGNORECASE):
                return True
        return False

    # ------------------------------------------------------------------ the checks
    def _coverage_gaps(self, reqs: list[Requirement], tcs: list[TestCase], round_no: int) -> list[Gap]:
        gaps: list[Gap] = []
        seen = qa_techniques.prd_context(reqs)
        for req in reqs:
            if req.status == "Needs clarification":
                continue
            facts = requirement_extractor.extract_facts(req)
            exps = qa_techniques.expectations(req, facts, seen)
            mine = [t for t in tcs if _covers(t, req.id)]
            if not mine:
                listed = "; ".join(e.title for e in exps if e.literal) or "the stated behaviour"
                gaps.append(self._gap(
                    round_no, req_id=req.id, category="Uncovered requirement",
                    missing_scenario=f"No test case traces to {req.id} ({req.title})",
                    reason=f"{req.id} is testable (\"{req.text[:120]}\") but no test case references it.",
                    suggested_coverage=f"Add: {listed}.", priority=req.priority or "High"))
                continue
            for exp in exps:
                if self.matched(exp, mine):
                    continue
                near = ", ".join(t.id for t in mine if t.test_type == exp.test_type) or ", ".join(t.id for t in mine)
                data = "; ".join(f"{k} = {v}" for k, v in exp.data.items())
                gaps.append(self._gap(
                    round_no, req_id=req.id, category=exp.category, missing_scenario=exp.scenario,
                    reason=f"{exp.reason} Existing test cases for {req.id}: {near}.",
                    suggested_coverage=f"{exp.test_type} test '{exp.title}'" + (f" with {data}" if data else "")
                                       + f". Expected: {exp.expected}",
                    priority=exp.priority, related_test_cases=[t.id for t in mine], technique=exp.key))
        return gaps

    def _duplicate_gaps(self, tcs: list[TestCase], round_no: int) -> list[Gap]:
        gaps = []
        for keep, dup, kind in duplicate_detector.find(tcs):
            what = "repeats" if kind == "duplicate" else "uses the same steps and test data as"
            gaps.append(self._gap(
                round_no, req_id=dup.req_id, category="Duplicate / overlap",
                missing_scenario=f"{dup.id} ({dup.req_id}) {what} {keep.id} ({keep.req_id})",
                reason=f"Both execute: {' -> '.join(keep.steps[:4])}"
                       + ("; only the expected result differs." if kind == "overlap" else "."),
                suggested_coverage=f"Merge {dup.id} into {keep.id}: keep {keep.id}, trace it to {keep.req_id} and "
                                   f"{dup.req_id}, and check both expected results in one run.",
                priority="Low", related_test_cases=[keep.id, dup.id]))
        return gaps

    def _ambiguity_gaps(self, reqs: list[Requirement], prd_name: str, round_no: int) -> list[Gap]:
        history = self.memory.ambiguity_history(prd_name, exclude_run=self.session.run_id)
        gaps = []
        for req in reqs:
            if not req.ambiguities:
                continue
            terms = ", ".join(f"'{a.term}'" for a in req.ambiguities)
            scenario = f"{req.id} wording {terms} has no measurable pass/fail criterion"
            earlier = history.get((req.id, scenario), [])
            reason = f"{req.id} says \"{req.text[:120]}\". A tester cannot decide pass or fail for {terms}."
            if req.status == "Needs clarification":
                reason += " No test case can be written until this is answered."
            if earlier:
                reason += f" Still unresolved: already raised in run(s) {', '.join(map(str, earlier))}."
            questions = " ".join(f"({i}) {a.term}: {a.question}" for i, a in enumerate(req.ambiguities, 1))
            gaps.append(self._gap(
                round_no, req_id=req.id, category="Ambiguous requirement", missing_scenario=scenario,
                reason=reason, suggested_coverage=f"Ask the product owner: {questions}",
                priority="High" if earlier else ("Medium" if req.status == "Needs clarification" else "Low"),
                status="Needs product owner"))
        return gaps

    # ------------------------------------------------------------------ main entry
    def review(self, reqs: list[Requirement], tcs: list[TestCase], round_no: int, prd_name: str) -> list[Gap]:
        found: dict[str, list[Gap]] = {}

        def check_coverage() -> dict[str, Any]:
            found["coverage"] = self._coverage_gaps(reqs, tcs, round_no)
            return {"gaps": len(found["coverage"])}

        def find_duplicates() -> dict[str, Any]:
            found["duplicates"] = self._duplicate_gaps(tcs, round_no)
            return {"duplicates": len(found["duplicates"])}

        def check_ambiguity() -> dict[str, Any]:
            found["ambiguity"] = self._ambiguity_gaps(reqs, prd_name, round_no)
            return {"ambiguous_items": len(found["ambiguity"])}

        def query_memory() -> dict[str, Any]:
            return {"unresolved_clarifications": {f"{k[0]} {k[1]}": v for k, v in
                                                  self.memory.ambiguity_history(prd_name, self.session.run_id).items()}}

        def submit_gaps(gaps: list[dict]) -> dict[str, Any]:
            try:
                self._submitted = [Gap(**{**g, "round": round_no}) for g in gaps]
            except ValidationError as exc:
                return {"error": f"Invalid gaps: {exc.errors()[:3]}"}
            return {"accepted": len(self._submitted)}

        registry = self.registry([
            Tool("check_coverage", "QA-technique checklist (EP, BVA, validation, error handling, security) against "
                 "the test cases of each requirement.", schema(), check_coverage),
            Tool("find_duplicates", "Find duplicate or overlapping test cases.", schema(), find_duplicates),
            Tool("check_ambiguity", "List untestable wording that needs the product owner.", schema(), check_ambiguity),
            Tool("query_memory", "Clarifications already raised for this PRD in earlier runs.", schema(), query_memory),
            Tool("submit_gaps", "Submit the final list of gaps.",
                 schema({"gaps": {"type": "array", "items": {"type": "object"}}}, ["gaps"]), submit_gaps),
        ])
        # Ambiguities are raised once (round 1); later rounds verify the fixes.
        tools = ["check_coverage", "find_duplicates"] + (["check_ambiguity", "query_memory"] if round_no == 1 else [])
        for tool in tools:
            registry.call(tool)
        gaps = found["coverage"] + found["duplicates"] + found.get("ambiguity", [])

        if self.llm:
            draft = [g.model_dump(include={"id", "req_id", "category", "missing_scenario", "reason",
                                           "suggested_coverage", "priority"}) for g in gaps]
            prompt = json.dumps({"round": round_no, "requirements": [r.model_dump() for r in reqs],
                                 "test_cases": [t.model_dump() for t in tcs if t.status == "Active"],
                                 "rule_based_draft": draft}, indent=1, default=str)
            self._submitted = None
            try:
                self.llm.run_tool_loop(SYSTEM_PROMPT, prompt, registry, max_turns=4, stop_after_tool="submit_gaps")
                if self._submitted:
                    gaps = self._submitted
            except LLMError as exc:
                self.note(f"Claude unavailable ({exc}); using the rule-based review")

        by_cat: dict[str, int] = {}
        for g in gaps:
            by_cat[g.category] = by_cat.get(g.category, 0) + 1
        self.note(f"Round {round_no} review: {len(gaps)} gaps {by_cat}",
                  decisions=[f"{g.id} [{g.category}] {g.req_id}: {g.missing_scenario}" for g in gaps[:15]])
        return gaps

    def coverage_pct(self, reqs: list[Requirement], tcs: list[TestCase]) -> float:
        """Share of the QA-technique checklist (plus requirement coverage) that the test cases satisfy."""
        seen = qa_techniques.prd_context(reqs)
        total = done = 0
        for req in reqs:
            if req.status == "Needs clarification":
                continue
            mine = [t for t in tcs if _covers(t, req.id)]
            for exp in qa_techniques.expectations(req, requirement_extractor.extract_facts(req), seen):
                total += 1
                done += self.matched(exp, mine)
        return round(100 * done / total, 1) if total else 0.0
