from taas_pipeline.agents import CoverageGapAgent, TestGenerationAgent
from taas_pipeline.models import TestCase
from taas_pipeline.tools import duplicate_detector


def _agents(settings, session, memory):
    return TestGenerationAgent(settings, session, memory), CoverageGapAgent(settings, session, memory)


def test_agent1_test_cases_have_every_required_field(settings, session, memory, telecom_text):
    a1, _ = _agents(settings, session, memory)
    a1.analyze(telecom_text)
    tcs = a1.generate(lessons={})
    assert tcs
    for t in tcs:
        assert all([t.id, t.req_id, t.title, t.scenario, t.preconditions, t.steps, t.expected_result, t.test_type,
                    t.priority]), t.id
    assert "REQ-011" not in {t.req_id for t in tcs}       # needs clarification -> no invented test
    first_160 = [t for t in tcs if t.req_id == "REQ-002" and t.test_type == "Boundary"]
    assert [t.title for t in first_160] == ["SMS message with 161 characters is rejected"]   # literal only


def test_agent2_gaps_are_specific_and_agent1_closes_them(settings, session, memory, telecom_text):
    a1, a2 = _agents(settings, session, memory)
    a1.analyze(telecom_text)
    a1.generate(lessons={})
    gaps = a2.review(a1.requirements, a1.test_cases, 1, "prd")
    boundary = [g for g in gaps if g.req_id == "REQ-002" and g.category == "Missing boundary"]
    assert {g.missing_scenario for g in boundary} == {
        "SMS message of exactly 160 characters (limit 160)", "SMS message of exactly 159 characters (limit 160)"}
    assert all("TC-002" in g.reason and g.suggested_coverage for g in boundary)
    amb = [g for g in gaps if g.category == "Ambiguous requirement"]
    assert [g.req_id for g in amb] == ["REQ-011"] and "'fast'" in amb[0].missing_scenario
    assert amb[0].status == "Needs product owner"

    added, _, _ = a1.address_gaps(gaps, 2)
    assert added > 0 and all(g.status == "Resolved" for g in gaps if g.category != "Ambiguous requirement")
    again = a2.review(a1.requirements, a1.test_cases, 2, "prd")
    assert [g for g in again if g.category != "Ambiguous requirement"] == []
    assert a2.coverage_pct(a1.requirements, a1.test_cases) == 100.0


def _tc(i, req, data, expected="ok"):
    return TestCase(id=f"TC-{i}", req_id=req, title="t", scenario="s", preconditions=["p"], steps=["Open", "Submit"],
                    test_data=data, expected_result=expected, test_type="Positive", priority="High")


def test_duplicate_detector_and_merge(settings, session, memory):
    tcs = [_tc(1, "REQ-001", {"a": "1"}), _tc(2, "REQ-002", {"a": "1"}), _tc(3, "REQ-003", {"a": "1"}, "other")]
    found = duplicate_detector.find(tcs)
    assert [(k.id, d.id, kind) for k, d, kind in found] == [("TC-1", "TC-2", "duplicate"), ("TC-1", "TC-3", "overlap")]

    a1, a2 = _agents(settings, session, memory)
    a1.test_cases = tcs
    gaps = a2._duplicate_gaps(tcs, 1)
    a1.address_gaps(gaps, 2)
    assert [t.status for t in tcs] == ["Active", "Merged", "Merged"]
    assert tcs[0].also_covers == ["REQ-002", "REQ-003"] and "Also (REQ-003): other" in tcs[0].expected_result
