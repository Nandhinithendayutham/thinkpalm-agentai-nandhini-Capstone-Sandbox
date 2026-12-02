from taas_pipeline.tools import ambiguity_checker
from taas_pipeline.tools.requirement_extractor import extract_facts, extract_requirements


def test_explicit_ids_kept_context_skipped_and_clar_items_separate(login_text):
    reqs, clars = extract_requirements(login_text)
    ids = [r.id for r in reqs]
    assert ids[:3] == ["REQ-001", "REQ-002", "REQ-003"] and "NFR-001" in ids
    assert all(r.id_source == "document" for r in reqs)
    assert clars == ["CLAR-001: The lockout duration after the restriction is not confirmed."]
    r3 = next(r for r in reqs if r.id == "REQ-003")
    assert r3.title == "Email format" and r3.acceptance.startswith("A malformed email")


def test_assigned_ids_and_scope_sections_are_not_requirements():
    text = ("# 3. Scope\n- Login using registered email address and password.\n"
            "# 5. Requirements\n- The password must be at least 8 characters.\n"
            "- The system shall lock the account after 5 failed login attempts.\n"
            "# Out of scope\n- Social login shall not be supported.\n")
    reqs, _ = extract_requirements(text)
    assert [(r.id, r.id_source) for r in reqs] == [("REQ-001", "assigned"), ("REQ-002", "assigned")]
    assert reqs[0].text == "The password must be at least 8 characters."  # nothing invented or rewritten


def test_functional_vs_non_functional_and_clarity(login_text):
    reqs = {r.id: r for r in extract_requirements(login_text)[0]}
    assert reqs["REQ-002"].type == "Functional"
    assert reqs["NFR-001"].type == "Non-functional" and reqs["NFR-001"].category == "Performance"
    assert reqs["NFR-003"].status == "Needs clarification"            # "user-friendly", nothing measurable
    assert reqs["NFR-003"].ambiguities[0].term == "user-friendly"


def test_facts(telecom_text):
    reqs = {r.id: r for r in extract_requirements(telecom_text)[0]}
    assert extract_facts(reqs["REQ-002"]).max_len == [("SMS message", 160)]
    assert extract_facts(reqs["REQ-004"]).digits == (10, 15)
    assert extract_facts(reqs["REQ-007"]).numeric == [("gt", 0.0)]
    assert reqs["REQ-002"].priority is None and reqs["REQ-011"].status == "Needs clarification"


def test_ambiguity_quotes_exact_words():
    found = ambiguity_checker.check("Requests are redirected to the login page or rejected after a configured "
                                    "threshold; the page should load fast.")
    terms = [a.term for a in found]
    assert "redirected to the login page or rejected" in terms and "fast" in terms
    assert any("threshold" in t for t in terms)
