import io

import openpyxl

from requirements.make_samples import minimal_pdf
from taas_pipeline.memory import LongTermMemory, SessionMemory
from taas_pipeline.pipeline import Orchestrator
from taas_pipeline.tools import exporter
from tests.unit.conftest import SAMPLES


def test_full_pipeline_on_every_input_format(settings, tmp_path):
    pdf = tmp_path / "prd.pdf"
    pdf.write_bytes(minimal_pdf((SAMPLES / "cbu_telecom_prd.md").read_text(encoding="utf-8").splitlines()))
    orch = Orchestrator(settings, use_memory=False)
    results = [orch.run(path=SAMPLES / "cbu_telecom_prd.docx"), orch.run(path=pdf),
               orch.run(path=SAMPLES / "cbu_telecom_prd.md"),
               orch.run(text="REQ-001: The SMS message must not exceed 160 characters.")]
    assert {len(r.requirements) for r in results[:3]} == {11}
    assert len({len(r.final_test_cases) for r in results[:3]}) == 1       # same PRD, same result in any format
    typed = results[3]
    assert typed.prd_name == "typed requirements" and len(typed.final_test_cases) >= 4
    for r in results:
        assert r.rounds[-1].coverage_pct == 100.0 and r.rounds[-1].gaps_actionable == 0


def test_memory_lessons_make_agent1_first_pass_better(settings):
    first = Orchestrator(settings).run(path=SAMPLES / "login_prd.docx")
    second = Orchestrator(settings).run(path=SAMPLES / "login_prd.docx")
    assert first.lessons_applied == [] and second.lessons_applied
    assert first.rounds[0].gaps_actionable > 0
    assert second.rounds[0].gaps_actionable < first.rounds[0].gaps_actionable
    assert second.rounds[0].test_cases_added > first.rounds[0].test_cases_added
    # without memory the agents start from scratch again
    nomem = Orchestrator(settings, use_memory=False).run(path=SAMPLES / "login_prd.docx")
    assert nomem.rounds[0].gaps_actionable == first.rounds[0].gaps_actionable


def test_unresolved_clarification_is_escalated(settings):
    Orchestrator(settings).run(path=SAMPLES / "login_prd.docx")
    second = Orchestrator(settings).run(path=SAMPLES / "login_prd.docx")
    amb = [g for g in second.gaps if g.category == "Ambiguous requirement"]
    assert amb and all(g.priority == "High" and "Still unresolved" in g.reason for g in amb)


def test_prd_change_detection_and_compare(settings):
    Orchestrator(settings).run(text="REQ-001: The password must be at least 8 characters.", name="v")
    r2 = Orchestrator(settings).run(text="REQ-001: The password must be at least 10 characters.\n"
                                         "REQ-002: The account shall lock after 5 failed login attempts.", name="v")
    assert r2.prd_changes["added"] == ["REQ-002"] and r2.prd_changes["changed"] == ["REQ-001"]
    mem = LongTermMemory(settings.db_path)
    diff = mem.compare_runs(1, 2)
    assert diff["agent2_round1_gaps"][0] >= 1 and "lessons_applied_in_b" in diff


def test_exports(settings):
    result = Orchestrator(settings, use_memory=False).run(path=SAMPLES / "login_prd.docx")
    wb = openpyxl.load_workbook(io.BytesIO(exporter.to_excel_bytes(result)))
    assert wb.sheetnames == ["Final Test Cases", "Coverage Gaps", "Requirements", "PRD Clarifications"]
    header = [c.value for c in wb["Final Test Cases"][1]]
    assert header[:10] == ["Test Case ID", "Requirement ID", "Test Case Title", "Test Scenario", "Preconditions",
                           "Test Steps", "Test Data", "Expected Result", "Test Type", "Priority"]
    assert exporter.to_csv_bytes(result).decode("utf-8-sig").startswith("Test Case ID,")


def test_session_trace(tmp_path):
    seen = []
    s = SessionMemory(7, on_event=seen.append)
    s.tool_call("A", "check_coverage", {}, {"gaps": 3}, True, 1.2)
    s.handoff("A", "B", {"gaps": ["x"]})
    assert s.save(tmp_path / "t.json").exists() and len(seen) == 2
