"""Orchestrator: PRD -> requirements -> Agent 1 test cases -> Agent 2 gaps -> Agent 1 fixes -> ... -> final set.

    PRD upload / text
          |
    Agent 1: extract requirements, generate test cases (memory: lessons learned)
          |                      ^
          v                      | gaps (feedback rounds)
    Agent 2: review coverage, duplicates, ambiguity (memory: unresolved clarifications)
          |
    Final consolidated test cases + open clarifications  -> long-term memory, report, exports
"""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from taas_pipeline.agents.coverage_gap_agent import CoverageGapAgent
from taas_pipeline.agents.test_generation_agent import TestGenerationAgent
from taas_pipeline.config import Settings, get_settings
from taas_pipeline.llm import LLMClient
from taas_pipeline.memory import LongTermMemory, SessionMemory
from taas_pipeline.models import ACTIONABLE, AnalysisResult, Gap, RoundSummary
from taas_pipeline.reporting import render_markdown
from taas_pipeline.tools import document_reader
from taas_pipeline.tools.document_reader import DocumentError


class Orchestrator:
    def __init__(self, settings: Settings | None = None, on_event: Callable[[dict[str, Any]], None] | None = None,
                 use_memory: bool = True) -> None:
        self.settings = settings or get_settings()
        self.on_event = on_event
        self.use_memory = use_memory
        self.memory = LongTermMemory(self.settings.db_path if use_memory else ":memory:")

    def load(self, path: str | Path | None = None, text: str | None = None, name: str | None = None
             ) -> tuple[str, str]:
        """Validate the input and return (prd_name, extracted text)."""
        if text is not None:
            return name or "typed requirements", document_reader.read_text_input(text)
        if path is None:
            raise DocumentError("Upload a PRD file or enter the requirements as text.")
        path = Path(path)
        return name or path.name, document_reader.read_document(path, self.settings.taas_max_upload_mb)

    def run(self, path: str | Path | None = None, text: str | None = None, name: str | None = None) -> AnalysisResult:
        s = self.settings
        prd_name, doc_text = self.load(path, text, name)
        prd_hash = hashlib.sha256(doc_text.encode("utf-8")).hexdigest()[:16]
        llm = None if s.offline else LLMClient(s)
        mode = "claude" if llm else "offline"
        run_id = self.memory.start_run(prd_name, prd_hash, mode if self.use_memory else f"{mode}/no-memory")
        session = SessionMemory(run_id, self.on_event)
        session.log("Orchestrator", f"Run {run_id}: '{prd_name}' (mode={mode}, long-term memory="
                    f"{'on' if self.use_memory else 'OFF'})")
        start = time.perf_counter()

        agent1 = TestGenerationAgent(s, session, self.memory, llm)
        agent2 = CoverageGapAgent(s, session, self.memory, llm)

        # Step 2: requirement analysis
        reqs = agent1.analyze(doc_text)
        if not reqs:
            raise DocumentError("No requirements found. Requirements should be bullet / numbered lines, 'shall / "
                                "must / should' sentences, or lines starting with an ID such as REQ-001.")
        changes = self.memory.prd_changes(prd_name, reqs, run_id)
        if changes:
            session.log("Orchestrator", f"This PRD was analysed before (run {changes['previous_run'][0]}): "
                        f"added {changes['added'] or 'none'}, removed {changes['removed'] or 'none'}, "
                        f"changed {changes['changed'] or 'none'}")

        # Step 3: Agent 1 first pass (lessons from memory)
        lessons = self.memory.lessons(exclude_run=run_id)
        agent1.generate(lessons)
        initial_count = len(agent1.test_cases)

        # Step 4 + feedback loop
        all_gaps: list[Gap] = []
        rounds: list[RoundSummary] = []
        added_last, merged_last, updated_last = initial_count, 0, 0
        for round_no in range(1, s.taas_feedback_rounds + 2):
            gaps = agent2.review(agent1.requirements, agent1.test_cases, round_no, prd_name)
            all_gaps += gaps
            actionable = [g for g in gaps if g.category in ACTIONABLE]
            rounds.append(RoundSummary(round=round_no, test_cases_added=added_last, test_cases_merged=merged_last,
                                       test_cases_updated=updated_last, gaps_found=len(gaps),
                                       gaps_actionable=len(actionable),
                                       coverage_pct=agent2.coverage_pct(agent1.requirements, agent1.test_cases)))
            if not actionable or round_no > s.taas_feedback_rounds:
                break
            session.handoff(agent2.name, agent1.name, {
                "round": round_no, "gaps": [f"{g.id} [{g.category}] {g.req_id}: {g.missing_scenario}"
                                            for g in actionable]})
            added_last, merged_last, updated_last = agent1.address_gaps(actionable, round_no + 1)
            session.handoff(agent1.name, agent2.name, {
                "round": round_no + 1, "added": added_last, "updated": updated_last, "merged": merged_last,
                "resolved": [f"{g.id} -> {', '.join(g.resolved_by)}" for g in actionable if g.status == "Resolved"]})

        insights = self._insights(lessons, all_gaps, changes)
        result = AnalysisResult(
            run_id=run_id, prd_name=prd_name, mode=mode, memory_enabled=self.use_memory,
            requirements=agent1.requirements, document_clarifications=agent1.document_clarifications,
            test_cases=agent1.test_cases, gaps=all_gaps, rounds=rounds, lessons_applied=agent1.lessons_applied,
            memory_insights=insights, prd_changes=changes,
        )
        self.memory.save_result(result, initial_count)
        if self.use_memory:
            self.memory.export_snapshot(s.snapshot_path)
        tag = f"run_{run_id}" if self.use_memory else f"run_{run_id}_no_memory"
        result.trace_path = str(session.save(s.sessions_dir / f"{tag}_trace.json"))
        report = s.reports_dir / f"{tag}.md"
        result.report_path = str(report)
        report.write_text(render_markdown(result, session), encoding="utf-8")
        session.log("Orchestrator", f"Run {run_id} finished in {time.perf_counter() - start:.1f}s: "
                    f"{len(result.final_test_cases)} final test cases, {len(result.open_gaps)} open items")
        return result

    @staticmethod
    def _insights(lessons: dict[str, int], gaps: list[Gap], changes: dict[str, list[str]]) -> list[str]:
        out = []
        if lessons:
            out.append("Agent 1 applied lessons from memory before Agent 2's review: "
                       + ", ".join(f"{c} ({n} run(s))" for c, n in sorted(lessons.items())))
        else:
            out.append("No lessons in memory yet: Agent 1 covered only what the PRD states literally.")
        escalated = [g for g in gaps if g.category == "Ambiguous requirement" and "Still unresolved" in g.reason]
        if escalated:
            out.append(f"{len(escalated)} clarification(s) escalated to High: unresolved in earlier runs of this PRD.")
        if changes and (changes["added"] or changes["removed"] or changes["changed"]):
            out.append(f"PRD changed since run {changes['previous_run'][0]}: added {changes['added'] or 'none'}, "
                       f"removed {changes['removed'] or 'none'}, changed {changes['changed'] or 'none'}.")
        elif changes:
            out.append(f"Same requirements as run {changes['previous_run'][0]} (no PRD changes).")
        return out
