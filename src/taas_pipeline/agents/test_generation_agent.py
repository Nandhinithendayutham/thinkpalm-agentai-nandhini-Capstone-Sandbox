"""Agent 1 - Test-Generation Agent.

1. Reads the PRD text and extracts requirements (IDs, functional / non-functional, clarity status).
2. Generates test cases for every testable requirement. The first pass covers what the PRD states
   literally; QA techniques that long-term memory says Agent 2 keeps asking for are applied up front.
3. Receives Agent 2's gaps and writes the missing test cases (or merges duplicates).

With an ANTHROPIC_API_KEY, Claude does steps 1-3 through submit_* tools (validated with Pydantic);
the rule-based tools are the fallback, so the pipeline always completes.
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import ValidationError

from taas_pipeline.agents.base import BaseAgent
from taas_pipeline.llm import LLMError
from taas_pipeline.models import ACTIONABLE, Gap, Requirement, TestCase
from taas_pipeline.tools import qa_techniques, requirement_extractor, test_case_builder
from taas_pipeline.tools.qa_techniques import ERROR_MESSAGE_CHECK, TECHNIQUE_OF, Expectation
from taas_pipeline.tools.registry import Tool, schema
from taas_pipeline.tools.requirement_extractor import Facts

EXTRACT_PROMPT = """You are the Test-Generation Agent of a QA team. Extract the requirements from the PRD.
Rules: keep IDs the PRD gives (REQ-001, NFR-003 ...); otherwise assign REQ-001, REQ-002 ... in order.
Only extract what the PRD states - never invent requirements. Scope, out-of-scope, actors, flows and
glossary are context, not requirements. type = Functional or Non-functional. status = Clear,
Testable with assumptions, or Needs clarification; for every vague phrase add an ambiguity with the quoted
term and the exact question for the product owner. CLAR-xxx items go to document_clarifications.
Call submit_requirements exactly once."""

GENERATE_PROMPT = """You are the Test-Generation Agent of a QA team. Write test cases for the requirements.
Each test case needs: id (TC-<req number>-<nn>, e.g. TC-004-01), req_id, title, scenario, preconditions (list),
steps (list), test_data (object of field -> value), expected_result, test_type (Positive, Negative, Boundary,
Validation, Error Handling, Security, Performance, Usability, Accessibility) and priority (High, Medium, Low).
Cover positive, negative, boundary and validation scenarios where the requirement implies them. Use concrete
values (e.g. 160 and 161 characters). Do not write tests for requirements whose status is Needs clarification.
If an expected result is not stated in the PRD, put the reason in "assumption". Call submit_test_cases once."""


class TestGenerationAgent(BaseAgent):
    __test__ = False
    name = "TestGenerationAgent"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.requirements: list[Requirement] = []
        self.document_clarifications: list[str] = []
        self.test_cases: list[TestCase] = []
        self.lessons_applied: list[str] = []
        self._submitted: dict[str, Any] = {}

    # ------------------------------------------------------------------ helpers
    def req(self, req_id: str) -> Requirement | None:
        return next((r for r in self.requirements if r.id == req_id), None)

    def catalogue(self) -> dict[str, tuple[Requirement, Facts, Expectation]]:
        """Every QA-technique scenario for every testable requirement, keyed by technique key."""
        seen = qa_techniques.prd_context(self.requirements)
        out = {}
        for r in self.requirements:
            if r.status == "Needs clarification":
                continue
            facts = requirement_extractor.extract_facts(r)
            for e in qa_techniques.expectations(r, facts, seen):
                out[e.key] = (r, facts, e)
        return out

    def _tools(self, doc_text: str = "") -> list[Tool]:
        def extract() -> dict[str, Any]:
            reqs, clars = requirement_extractor.extract_requirements(doc_text)
            self.requirements, self.document_clarifications = reqs, clars
            return {"requirements": len(reqs), "ids": [r.id for r in reqs], "document_clarifications": len(clars)}

        def query_memory() -> dict[str, Any]:
            return {"lessons": self.memory.lessons(exclude_run=self.session.run_id)}

        def submit_requirements(requirements: list[dict], document_clarifications: list[str]) -> dict[str, Any]:
            try:
                reqs = [Requirement(**r) for r in requirements]
            except ValidationError as exc:
                return {"error": f"Invalid requirements: {exc.errors()[:3]}"}
            if len({r.id for r in reqs}) != len(reqs) or not reqs:
                return {"error": "Requirement IDs must be unique and at least one requirement is needed"}
            self._submitted["requirements"] = (reqs, document_clarifications)
            return {"accepted": len(reqs)}

        def submit_test_cases(test_cases: list[dict]) -> dict[str, Any]:
            known = {r.id for r in self.requirements}
            try:
                tcs = [TestCase(**{**t, "origin": "Claude"}) for t in test_cases]
            except ValidationError as exc:
                return {"error": f"Invalid test cases: {exc.errors()[:3]}"}
            bad = [t.id for t in tcs if t.req_id not in known]
            if bad or not tcs:
                return {"error": f"Unknown requirement IDs in {bad}" if bad else "No test cases"}
            self._submitted["test_cases"] = tcs
            return {"accepted": len(tcs)}

        def build_test_cases(lessons: list[str]) -> dict[str, Any]:
            return {"test_cases": len(self._rule_based_cases(set(lessons)))}

        return [
            Tool("extract_requirements", "Rule-based extraction of numbered requirements from the PRD text.",
                 schema(), extract),
            Tool("query_memory", "Lessons learned: gap categories Agent 2 found in earlier first passes.",
                 schema(), query_memory),
            Tool("build_test_cases", "Rule-based test-case builder (literal PRD scenarios + learned techniques).",
                 schema({"lessons": {"type": "array", "items": {"type": "string"}}}, ["lessons"]),
                 build_test_cases),
            Tool("submit_requirements", "Submit the extracted requirements.",
                 schema({"requirements": {"type": "array", "items": {"type": "object"}},
                         "document_clarifications": {"type": "array", "items": {"type": "string"}}},
                        ["requirements", "document_clarifications"]), submit_requirements),
            Tool("submit_test_cases", "Submit test cases.",
                 schema({"test_cases": {"type": "array", "items": {"type": "object"}}}, ["test_cases"]),
                 submit_test_cases),
        ]

    def _claude(self, prompt_system: str, prompt: str, registry, submit_tool: str) -> Any:
        if not self.llm:
            return None
        self._submitted.pop(submit_tool.replace("submit_", ""), None)
        try:
            self.llm.run_tool_loop(prompt_system, prompt, registry, max_turns=4, stop_after_tool=submit_tool)
        except LLMError as exc:
            self.note(f"Claude unavailable ({exc}); using the rule-based tool instead")
            return None
        return self._submitted.get(submit_tool.replace("submit_", ""))

    # ------------------------------------------------------------------ step 2: requirement analysis
    def analyze(self, doc_text: str) -> list[Requirement]:
        registry = self.registry(self._tools(doc_text))
        registry.call("extract_requirements")
        claude = self._claude(EXTRACT_PROMPT, f"PRD:\n{doc_text}", registry, "submit_requirements")
        if claude:
            self.requirements, self.document_clarifications = claude
        counts = {s: sum(r.status == s for r in self.requirements)
                  for s in ("Clear", "Testable with assumptions", "Needs clarification")}
        self.note(f"Extracted {len(self.requirements)} requirements "
                  f"({sum(r.type == 'Functional' for r in self.requirements)} functional, "
                  f"{sum(r.type == 'Non-functional' for r in self.requirements)} non-functional): {counts}"
                  + (" [Claude]" if claude else " [rules]"),
                  requirements=[f"{r.id} [{r.type}] {r.title}" for r in self.requirements])
        return self.requirements

    # ------------------------------------------------------------------ step 3: test generation
    @staticmethod
    def _enhance(exp: Expectation, cases: list[TestCase]) -> TestCase | None:
        """Error-message checks extend the existing rejection test instead of duplicating it."""
        target = next((t for t in cases if exp.enhances and t.technique == exp.enhances and t.status == "Active"),
                      None)
        if target and ERROR_MESSAGE_CHECK not in target.expected_result:
            target.expected_result = f"{target.expected_result} {ERROR_MESSAGE_CHECK}"
        return target

    def _rule_based_cases(self, lessons: set[str]) -> list[TestCase]:
        cases: list[TestCase] = []
        for (req, facts, exp) in self.catalogue().values():
            if exp.literal or exp.category in lessons:
                if self._enhance(exp, cases):
                    continue
                origin = "Agent 1 - initial" if exp.literal else f"Agent 1 - initial (lesson: {exp.category})"
                cases.append(test_case_builder.build(req, facts, exp, cases, origin))
        self.test_cases = cases
        return cases

    def generate(self, lessons: dict[str, int]) -> list[TestCase]:
        registry = self.registry(self._tools())
        registry.call("query_memory")
        learned = set(lessons)
        self.lessons_applied = [f"{c}: apply {TECHNIQUE_OF[c]} (Agent 2 found these in {n} earlier run(s))"
                                for c, n in sorted(lessons.items())]
        payload = {"requirements": [r.model_dump() for r in self.requirements],
                   "lessons_from_memory": self.lessons_applied}
        claude = self._claude(GENERATE_PROMPT, json.dumps(payload, indent=1), registry, "submit_test_cases")
        if claude:
            self.test_cases = claude
        else:
            registry.call("build_test_cases", {"lessons": sorted(learned)})
        by_type: dict[str, int] = {}
        for t in self.test_cases:
            by_type[t.test_type] = by_type.get(t.test_type, 0) + 1
        self.note(f"Round 1: generated {len(self.test_cases)} test cases {by_type}"
                  + (f"; applied {len(learned)} lesson(s) from memory" if learned else ""),
                  plan=self.lessons_applied)
        return self.test_cases

    # ------------------------------------------------------------------ feedback: fix the gaps
    def address_gaps(self, gaps: list[Gap], round_no: int) -> tuple[int, int, int]:
        catalogue = self.catalogue()
        added = merged = updated = 0
        for gap in [g for g in gaps if g.category in ACTIONABLE and g.status == "Open"]:
            if gap.category == "Duplicate / overlap" and len(gap.related_test_cases) == 2:
                keep = next((t for t in self.test_cases if t.id == gap.related_test_cases[0]), None)
                dup = next((t for t in self.test_cases if t.id == gap.related_test_cases[1]), None)
                if keep and dup and dup.status == "Active":
                    dup.status, dup.merged_into = "Merged", keep.id
                    if dup.req_id not in [keep.req_id, *keep.also_covers]:
                        keep.also_covers.append(dup.req_id)
                    if dup.expected_result.strip() != keep.expected_result.strip():
                        keep.expected_result = f"{keep.expected_result} Also ({dup.req_id}): {dup.expected_result}"
                    gap.status, gap.resolved_by = "Resolved", [f"merged {dup.id} into {keep.id}"]
                    merged += 1
                continue
            new: list[TestCase] = []
            if gap.category == "Uncovered requirement":
                for r, f, e in catalogue.values():
                    if r.id == gap.req_id and e.literal:
                        new.append(test_case_builder.build(r, f, e, self.test_cases + new, f"Agent 1 - from {gap.id}"))
                if not new and (r := self.req(gap.req_id)) is not None:
                    new = [test_case_builder.build_from_gap(r, gap, self.test_cases)]
            elif gap.technique in catalogue:
                r, f, e = catalogue[gap.technique]
                if (target := self._enhance(e, self.test_cases)) is not None:
                    gap.status, gap.resolved_by = "Resolved", [f"updated {target.id}"]
                    updated += 1
                    continue
                new = [test_case_builder.build(r, f, e, self.test_cases, f"Agent 1 - from {gap.id}")]
            elif (r := self.req(gap.req_id)) is not None:
                new = [test_case_builder.build_from_gap(r, gap, self.test_cases)]
            for tc in new:
                self.test_cases.append(tc)
            if new:
                gap.status, gap.resolved_by = "Resolved", [t.id for t in new]
                added += len(new)
        self.note(f"Round {round_no}: for Agent 2's gaps wrote {added} new test cases, updated {updated} and merged "
                  f"{merged} duplicates")
        return added, merged, updated
