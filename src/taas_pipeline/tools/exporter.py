"""exporter tool: final consolidated test cases, gaps and requirements as Excel / CSV / JSON."""

from __future__ import annotations

import io
import json

import pandas as pd

from taas_pipeline.models import AnalysisResult


def test_cases_frame(result: AnalysisResult, include_merged: bool = False) -> pd.DataFrame:
    rows = []
    for t in result.test_cases:
        if t.status != "Active" and not include_merged:
            continue
        rows.append({
            "Test Case ID": t.id, "Requirement ID": ", ".join([t.req_id, *t.also_covers]),
            "Test Case Title": t.title, "Test Scenario": t.scenario,
            "Preconditions": "\n".join(t.preconditions),
            "Test Steps": "\n".join(f"{i}. {s}" for i, s in enumerate(t.steps, 1)),
            "Test Data": "\n".join(f"{k}: {v}" for k, v in t.test_data.items()),
            "Expected Result": t.expected_result, "Test Type": t.test_type, "Priority": t.priority,
            "Origin": t.origin, "Assumption": t.assumption,
            **({"Status": t.status if t.status == "Active" else f"Merged into {t.merged_into}"}
               if include_merged else {}),
        })
    return pd.DataFrame(rows)


def gaps_frame(result: AnalysisResult) -> pd.DataFrame:
    return pd.DataFrame([{
        "Gap ID": g.id, "Round": g.round, "Requirement ID": g.req_id, "Category": g.category,
        "Missing Scenario": g.missing_scenario, "Reason": g.reason, "Suggested Coverage": g.suggested_coverage,
        "Priority": g.priority, "Status": g.status, "Resolved By": ", ".join(g.resolved_by),
    } for g in result.gaps])


def requirements_frame(result: AnalysisResult) -> pd.DataFrame:
    active = result.final_test_cases
    return pd.DataFrame([{
        "Requirement ID": r.id, "Title": r.title, "Requirement": r.text, "Acceptance Criteria": r.acceptance,
        "Type": r.type, "Category": r.category, "Status": r.status,
        "Clarification Needed": "; ".join(f"'{a.term}': {a.question}" for a in r.ambiguities),
        "Test Cases": sum(1 for t in active if r.id == t.req_id or r.id in t.also_covers),
    } for r in result.requirements])


def to_excel_bytes(result: AnalysisResult) -> bytes:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        test_cases_frame(result).to_excel(writer, sheet_name="Final Test Cases", index=False)
        gaps_frame(result).to_excel(writer, sheet_name="Coverage Gaps", index=False)
        requirements_frame(result).to_excel(writer, sheet_name="Requirements", index=False)
        pd.DataFrame({"Document clarification items": result.document_clarifications}).to_excel(
            writer, sheet_name="PRD Clarifications", index=False)
        for sheet in writer.sheets.values():
            for column in sheet.columns:
                sheet.column_dimensions[column[0].column_letter].width = 28
    return buffer.getvalue()


def to_csv_bytes(result: AnalysisResult) -> bytes:
    return test_cases_frame(result).to_csv(index=False).encode("utf-8-sig")


def to_json_bytes(result: AnalysisResult) -> bytes:
    return json.dumps(result.model_dump(), indent=2, default=str).encode("utf-8")
