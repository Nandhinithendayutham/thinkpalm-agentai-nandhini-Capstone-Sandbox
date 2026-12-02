"""Markdown QA report: requirements, gaps by round, final consolidated test cases, open clarifications."""

from __future__ import annotations

from taas_pipeline.memory.short_term_memory import SessionMemory
from taas_pipeline.models import AnalysisResult


def _c(text: str, n: int = 120) -> str:
    text = str(text).replace("|", "/").replace("\n", " ")
    return text if len(text) <= n else text[: n - 1] + "…"


def render_markdown(result: AnalysisResult, session: SessionMemory | None = None) -> str:
    final = result.final_test_cases
    out = [
        f"# QA test design report - run {result.run_id}",
        "",
        f"- PRD: **{result.prd_name}**  |  Mode: **{result.mode}**  |  Long-term memory: "
        f"**{'on' if result.memory_enabled else 'OFF'}**",
        f"- Requirements: **{len(result.requirements)}**  |  Final test cases: **{len(final)}**  |  "
        f"Gaps found: **{len(result.gaps)}** (resolved {sum(g.status == 'Resolved' for g in result.gaps)}, "
        f"open {len(result.open_gaps)})",
        "",
        "## Rounds",
        "| Round | Test cases added | Updated | Merged | Gaps found | Actionable | Checklist coverage |",
        "|---|---|---|---|---|---|---|",
    ]
    out += [f"| {r.round} | {r.test_cases_added} | {r.test_cases_updated} | {r.test_cases_merged} | {r.gaps_found} | "
            f"{r.gaps_actionable} | {r.coverage_pct}% |" for r in result.rounds]
    if result.lessons_applied:
        out += ["", "**Lessons from memory applied by Agent 1:**"] + [f"- {x}" for x in result.lessons_applied]

    out += ["", "## Requirements", "| ID | Type | Category | Title | Status |", "|---|---|---|---|---|"]
    out += [f"| {r.id} | {r.type} | {r.category} | {_c(r.title, 60)} | {r.status} |" for r in result.requirements]

    out += ["", "## Coverage gaps (Agent 2)",
            "| Gap | Round | Req | Category | Missing scenario | Reason | Suggested coverage | Status |",
            "|---|---|---|---|---|---|---|---|"]
    out += [f"| {g.id} | {g.round} | {g.req_id} | {g.category} | {_c(g.missing_scenario, 70)} | {_c(g.reason, 110)} | "
            f"{_c(g.suggested_coverage, 110)} | {g.status}{' -> ' + ', '.join(g.resolved_by) if g.resolved_by else ''} |"
            for g in result.gaps]

    out += ["", f"## Final consolidated test cases ({len(final)})",
            "| ID | Req | Title | Type | Priority | Test data | Expected result | Origin |",
            "|---|---|---|---|---|---|---|---|"]
    out += [f"| {t.id} | {', '.join([t.req_id, *t.also_covers])} | {_c(t.title, 60)} | {t.test_type} | {t.priority} | "
            f"{_c('; '.join(f'{k}: {v}' for k, v in t.test_data.items()), 60)} | {_c(t.expected_result, 80)} | "
            f"{t.origin} |" for t in final]

    open_items = [g for g in result.gaps if g.status == "Needs product owner"]
    if open_items or result.document_clarifications:
        out += ["", "## Open clarifications for the product owner"]
        out += [f"- **{g.req_id}** {g.missing_scenario}: {g.suggested_coverage.replace('Ask the product owner: ', '')}"
                f" _(priority {g.priority})_" for g in open_items]
        out += [f"- {c} _(from the PRD)_" for c in result.document_clarifications]

    out += ["", "## Memory insights"] + [f"- {i}" for i in result.memory_insights]
    if session:
        out += ["", "## Agent handoffs"]
        out += [f"- **{h['from']} -> {h['to']}** (round {h['payload'].get('round')}): "
                f"{_c(str(h['payload']), 300)}" for h in session.handoffs]
    return "\n".join(out) + "\n"
