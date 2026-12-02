"""Typed records exchanged between the tools, the two agents, memory and the UI."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

TestType = Literal["Positive", "Negative", "Boundary", "Validation", "Error Handling", "Security", "Performance",
                   "Usability", "Accessibility"]
Priority = Literal["High", "Medium", "Low"]
GapCategory = Literal[
    "Uncovered requirement", "Missing positive", "Missing negative", "Missing boundary", "Missing validation",
    "Missing error handling", "Missing security", "Duplicate / overlap", "Ambiguous requirement",
]
# Gap categories Agent 1 can fix by writing (or merging) test cases. Ambiguities go to the product owner.
ACTIONABLE = {"Uncovered requirement", "Missing positive", "Missing negative", "Missing boundary",
              "Missing validation", "Missing error handling", "Missing security", "Duplicate / overlap"}


class Ambiguity(BaseModel):
    term: str            # the vague words quoted from the requirement
    question: str        # what must be clarified


class Requirement(BaseModel):
    id: str                                   # ID from the PRD (REQ-001, NFR-003 ...) or assigned REQ-001 ...
    title: str = ""
    text: str
    acceptance: str = ""                      # acceptance criteria, when the PRD gives them
    type: Literal["Functional", "Non-functional"] = "Functional"
    category: str = "General"
    priority: Priority | None = None          # from the PRD, when stated
    status: Literal["Clear", "Testable with assumptions", "Needs clarification"] = "Clear"
    ambiguities: list[Ambiguity] = Field(default_factory=list)
    id_source: Literal["document", "assigned"] = "document"


class TestCase(BaseModel):
    __test__ = False  # not a pytest class

    id: str
    req_id: str
    title: str
    scenario: str
    preconditions: list[str]
    steps: list[str]
    test_data: dict[str, str] = Field(default_factory=dict)
    expected_result: str
    test_type: TestType
    priority: Priority
    also_covers: list[str] = Field(default_factory=list)   # other requirement IDs (after a merge)
    origin: str = "Agent 1 - initial"                      # or "Agent 1 - from GAP-004" / "Claude"
    technique: str = ""                                    # checklist key (e.g. len-max-160-reject)
    assumption: str = ""
    status: Literal["Active", "Merged"] = "Active"
    merged_into: str = ""


class Gap(BaseModel):
    id: str
    req_id: str
    category: GapCategory
    missing_scenario: str
    reason: str
    suggested_coverage: str
    priority: Priority = "Medium"
    related_test_cases: list[str] = Field(default_factory=list)
    technique: str = ""                   # checklist key Agent 1 can implement
    status: Literal["Open", "Resolved", "Needs product owner"] = "Open"
    resolved_by: list[str] = Field(default_factory=list)
    round: int = 1


class RoundSummary(BaseModel):
    round: int
    test_cases_added: int
    test_cases_merged: int
    test_cases_updated: int = 0
    gaps_found: int
    gaps_actionable: int
    coverage_pct: float


class AnalysisResult(BaseModel):
    run_id: int
    prd_name: str
    mode: str
    memory_enabled: bool
    requirements: list[Requirement]
    document_clarifications: list[str] = Field(default_factory=list)  # CLAR-xxx items written in the PRD
    test_cases: list[TestCase]                                         # all, including merged ones
    gaps: list[Gap]                                                     # every gap, all rounds
    rounds: list[RoundSummary]
    lessons_applied: list[str] = Field(default_factory=list)
    memory_insights: list[str] = Field(default_factory=list)
    prd_changes: dict[str, list[str]] = Field(default_factory=dict)
    trace_path: str = ""
    report_path: str = ""

    @property
    def final_test_cases(self) -> list[TestCase]:
        return [t for t in self.test_cases if t.status == "Active"]

    @property
    def open_gaps(self) -> list[Gap]:
        return [g for g in self.gaps if g.status != "Resolved"]
