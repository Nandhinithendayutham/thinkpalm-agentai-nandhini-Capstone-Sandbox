"""Streamlit UI: PRD -> Agent 1 test cases -> Agent 2 coverage gaps -> Agent 1 fixes -> final test cases.

Run:  streamlit run ui/app.py
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

import taas_pipeline
from taas_pipeline.config import PROJECT_ROOT, get_settings
from taas_pipeline.memory import LongTermMemory
from taas_pipeline.pipeline import Orchestrator
from taas_pipeline.tools import exporter
from taas_pipeline.tools.document_reader import DocumentError, read_bytes

st.set_page_config(page_title="Agentic QA - PRD to Test Cases", layout="wide")
settings = get_settings()
memory = LongTermMemory(settings.db_path)

# Streamlit reloads this script on every refresh, but not the imported package: warn if the code is newer.
if max(f.stat().st_mtime for f in (PROJECT_ROOT / "src" / "taas_pipeline").rglob("*.py")) > taas_pipeline.LOADED_AT:
    st.error("The code was updated after this Streamlit process started. Restart it: Ctrl+C, then "
             "`streamlit run ui/app.py`.")

with st.sidebar:
    st.header("Settings")
    has_key = bool(settings.anthropic_api_key)
    offline = st.toggle("Offline mode (rule-based agents)", value=not has_key, disabled=not has_key,
                        help="Add ANTHROPIC_API_KEY to .env to let Claude analyse the PRD and review coverage.")
    use_memory = st.toggle("Use long-term memory", value=True,
                           help="Off: the agents run without lessons from earlier runs and nothing is saved.")
    rounds = st.slider("Max feedback rounds (Agent 2 → Agent 1)", 1, 3, 2)
    st.caption(f"Model: `{settings.taas_model}` · {'offline rules' if offline else 'Claude'}")

st.title("🧪 Agentic QA: PRD → Test Cases")
st.caption("Agent 1 generates test cases · Agent 2 finds coverage gaps · Agent 1 closes them · final consolidated "
           "test cases")

tabs = st.tabs(["1 · PRD input", "2 · Requirements", "3 · Agent collaboration", "4 · Coverage gaps",
                "5 · Final test cases", "6 · Memory"])

# ------------------------------------------------------------------ 1. PRD input
with tabs[0]:
    mode = st.radio("Input", ["Upload PRD", "Enter requirements as text"], horizontal=True)
    source: dict = {}
    if mode == "Upload PRD":
        upload = st.file_uploader("PRD document (PDF, DOCX, DOC, TXT, MD)", type=["pdf", "docx", "doc", "txt", "md"])
        if upload:
            data = upload.getvalue()
            try:
                extracted = read_bytes(upload.name, data, settings.taas_max_upload_mb)
                target = settings.uploads_dir / Path(upload.name).name
                target.write_bytes(data)
                source = {"path": str(target)}
                st.success(f"{upload.name} is valid ({len(data) // 1024} KB). Click Analyse PRD.")
                with st.expander("Extracted text"):
                    st.code(extracted[:8000], language="markdown")
            except DocumentError as exc:
                st.error(f"Cannot use {upload.name}: {exc}")
    else:
        text = st.text_area("One requirement per line", height=220, placeholder=(
            "REQ-001: The SMS message must not exceed 160 characters.\n"
            "REQ-002: The email address and password fields shall be mandatory.\n"
            "REQ-003: Login with invalid credentials must fail with a generic error message."))
        if text.strip():
            source = {"text": text, "name": "typed requirements"}

    if st.button("▶ Analyse PRD", type="primary", disabled=not source):
        run_settings = get_settings(taas_offline=offline, taas_feedback_rounds=rounds)
        with st.status("Agents at work…", expanded=True) as status:
            def on_event(e: dict) -> None:
                if e["type"] == "log":
                    st.write(f"**{e['agent']}**: {e['message']}")
                elif e["type"] == "handoff":
                    st.write(f"🔁 {e['from']} → {e['to']}")
            try:
                result = Orchestrator(run_settings, on_event=on_event, use_memory=use_memory).run(**source)
                st.session_state["result"] = result
                status.update(label=f"Done: {len(result.final_test_cases)} final test cases", state="complete")
            except DocumentError as exc:
                status.update(label="Cannot analyse this input", state="error")
                st.error(str(exc))
            except Exception as exc:  # show any failure in the page
                status.update(label="Analysis failed", state="error")
                st.exception(exc)

result = st.session_state.get("result")


def need_result() -> bool:
    if not result:
        st.info("Analyse a PRD first (tab 1).")
    return bool(result)


# ------------------------------------------------------------------ 2. requirements
with tabs[1]:
    if need_result():
        reqs = result.requirements
        c = st.columns(4)
        c[0].metric("Requirements", len(reqs))
        c[1].metric("Functional / Non-functional", f"{sum(r.type == 'Functional' for r in reqs)} / "
                                                     f"{sum(r.type == 'Non-functional' for r in reqs)}")
        c[2].metric("Testable with assumptions", sum(r.status == "Testable with assumptions" for r in reqs))
        c[3].metric("Needs clarification", sum(r.status == "Needs clarification" for r in reqs))
        st.dataframe(exporter.requirements_frame(result), hide_index=True, width="stretch")
        if result.document_clarifications:
            st.subheader("Clarification items written in the PRD")
            for item in result.document_clarifications:
                st.write(f"• {item}")

# ------------------------------------------------------------------ 3. agent collaboration
with tabs[2]:
    if need_result():
        st.markdown("**Agent 1 (Test-Generation)** writes test cases → **Agent 2 (Coverage-Gap)** reviews them "
                    "independently → gaps go back to Agent 1 → Agent 2 verifies.")
        st.dataframe(pd.DataFrame([r.model_dump() for r in result.rounds]).rename(columns={
            "round": "Round", "test_cases_added": "Test cases added", "test_cases_merged": "Merged",
            "test_cases_updated": "Updated", "gaps_found": "Gaps found", "gaps_actionable": "Actionable gaps",
            "coverage_pct": "Checklist coverage %"}), hide_index=True)
        if result.lessons_applied:
            st.info("Lessons from memory applied by Agent 1 in its first pass:\n\n"
                    + "\n".join(f"- {x}" for x in result.lessons_applied))
        trace = json.loads(Path(result.trace_path).read_text(encoding="utf-8"))
        st.subheader("Handoffs between the agents")
        for h in trace["handoffs"]:
            with st.expander(f"Round {h['payload'].get('round')}: {h['from']} → {h['to']}"):
                st.json(h["payload"])
        st.subheader("Tool calls")
        calls = pd.DataFrame([e for e in trace["events"] if e["type"] == "tool_call"])
        if not calls.empty:
            st.dataframe(calls[["ts", "agent", "tool", "ok", "ms", "result"]], hide_index=True, width="stretch")

# ------------------------------------------------------------------ 4. coverage gaps
with tabs[3]:
    if need_result():
        gaps = exporter.gaps_frame(result)
        c = st.columns(3)
        c[0].metric("Gaps found", len(gaps))
        c[1].metric("Resolved by Agent 1", int((gaps["Status"] == "Resolved").sum()) if len(gaps) else 0)
        c[2].metric("Need the product owner", int((gaps["Status"] == "Needs product owner").sum()) if len(gaps) else 0)
        if len(gaps):
            cats = st.multiselect("Category", sorted(gaps["Category"].unique()), default=sorted(gaps["Category"].unique()))
            st.dataframe(gaps[gaps["Category"].isin(cats)], hide_index=True, width="stretch")

# ------------------------------------------------------------------ 5. final test cases
with tabs[4]:
    if need_result():
        frame = exporter.test_cases_frame(result)
        c = st.columns(3)
        req_f = c[0].multiselect("Requirement", sorted({t.req_id for t in result.final_test_cases}))
        type_f = c[1].multiselect("Test type", sorted(frame["Test Type"].unique()) if len(frame) else [])
        prio_f = c[2].multiselect("Priority", ["High", "Medium", "Low"])
        view = frame
        if req_f:
            view = view[view["Requirement ID"].apply(lambda v: any(r in v for r in req_f))]
        if type_f:
            view = view[view["Test Type"].isin(type_f)]
        if prio_f:
            view = view[view["Priority"].isin(prio_f)]
        st.write(f"**{len(view)} of {len(frame)} test cases**")
        st.dataframe(view, hide_index=True, width="stretch", height=520)
        d = st.columns(3)
        d[0].download_button("⬇ Excel", exporter.to_excel_bytes(result), f"test_cases_run_{result.run_id}.xlsx")
        d[1].download_button("⬇ CSV", exporter.to_csv_bytes(result), f"test_cases_run_{result.run_id}.csv")
        d[2].download_button("⬇ JSON", exporter.to_json_bytes(result), f"analysis_run_{result.run_id}.json")
        merged = [t for t in result.test_cases if t.status == "Merged"]
        if merged:
            st.caption("Merged duplicates: " + ", ".join(f"{t.id} → {t.merged_into}" for t in merged))

# ------------------------------------------------------------------ 6. memory
with tabs[5]:
    runs = memory.finished_runs()
    if not runs:
        st.write("No runs stored yet.")
    else:
        st.subheader("Past runs")
        st.dataframe(pd.DataFrame(runs)[["id", "prd_name", "mode", "requirements", "initial_test_cases",
                                         "round1_gaps", "round1_coverage", "final_test_cases", "open_gaps"]]
                     .rename(columns={"id": "Run", "prd_name": "PRD", "mode": "Mode", "requirements": "Requirements",
                                      "initial_test_cases": "Agent 1 first pass", "round1_gaps": "Agent 2 round-1 gaps",
                                      "round1_coverage": "Round-1 coverage %", "final_test_cases": "Final test cases",
                                      "open_gaps": "Open items"}), hide_index=True, width="stretch")
        st.subheader("Lessons learned by Agent 1")
        lessons = memory.lessons()
        st.write("\n".join(f"- **{k}**: found in {v} run(s), now applied up front" for k, v in lessons.items())
                 or "None yet.")
        if len(runs) >= 2:
            st.subheader("Before / after")
            ids = [r["id"] for r in runs]
            a, b = st.columns(2)
            run_a = a.selectbox("Run A", ids, index=0)
            run_b = b.selectbox("Run B", ids, index=len(ids) - 1)
            diff = memory.compare_runs(run_a, run_b)
            rows = [("Agent 1 first-pass test cases", *diff["agent1_first_pass_test_cases"]),
                    ("Agent 2 round-1 gaps", *diff["agent2_round1_gaps"]),
                    ("Round-1 checklist coverage %", *diff["round1_coverage_pct"])]
            rows += [(f"  {cat}", *vals) for cat, vals in diff["gaps_by_category"].items()]
            st.dataframe(pd.DataFrame(rows, columns=["Metric", f"Run {run_a}", f"Run {run_b}"]), hide_index=True)
            if diff["lessons_applied_in_b"]:
                st.write("**Lessons Agent 1 applied in run " + str(run_b) + ":**")
                for lesson in diff["lessons_applied_in_b"]:
                    st.write(f"- {lesson}")
            with st.expander("Raw comparison (JSON)"):
                st.json(diff)
        if result and result.memory_insights:
            st.subheader("This run")
            for line in result.memory_insights:
                st.write(f"🧠 {line}")
