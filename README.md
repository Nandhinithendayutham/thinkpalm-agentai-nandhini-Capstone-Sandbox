# Sandbox D12 — Agentic QA: PRD → Test Cases (CBU TAAS)

![CI](https://github.com/Nandhinithendayutham/thinkpalm-agentai-nandhini-Capstone-Sandbox/actions/workflows/ci.yml/badge.svg)

> 🎥 **Loom walkthrough (≤ 5 min):** <add-loom-link-here>
> 👤 **Author:** Nandhini, Lab 3 Capstone Sandbox (D12), CBU TAAS track

## 1. Overview

You upload a Product Requirement Document (PRD), and two AI agents work together to produce a complete,
reviewed set of test cases:

1. The system reads the PRD and extracts numbered requirements.
2. **Agent 1 (Test-Generation)** writes test cases for them.
3. **Agent 2 (Coverage-Gap Analysis)** independently reviews the requirements and those test cases, and reports specific gaps.
4. The gaps go back to **Agent 1**, which writes the missing test cases.
5. Agent 2 verifies again, and the system shows the **final consolidated test cases**.

There is no test execution. The focus is the collaboration between the two agents and the quality of the test design.

## 2. Problem statement

Writing test cases from a PRD by hand is slow, and coverage depends on the tester. Boundary values,
per-field validation, error messages and security cases are the first things to be missed. Vague
requirements ("should feel fast", "appropriate message") are often turned into tests with a made-up
pass criterion instead of being sent back to the product owner. This project:
- automates the first draft,
- uses a second agent to review it against standard QA techniques,
- never invents requirements or expected behaviour,
- remembers what it missed before, so the next run starts better.

## 3. Architecture

![System architecture: presentation, orchestration, agent, tool, memory and storage layers](docs/architecture.png)

| Layer | Components | Responsibility |
|---|---|---|
| 1. Presentation | Streamlit UI (`ui/app.py`), Typer CLI (`taas`) | PRD upload / text input, results, downloads |
| 2. Orchestration | `pipeline/orchestrator.py` | Validates the PRD and runs Agent 1 → Agent 2 → feedback rounds → final test cases. Saves memory and the report. |
| 3. Agents | Agent 1 Test-Generation, Agent 2 Coverage-Gap Analysis | Generate test cases, then review and close gaps in a loop |
| 4. Tools | document_reader, requirement_extractor, ambiguity_checker, qa_techniques, test_case_builder, duplicate_detector, exporter | Deterministic custom tools, all called through `ToolRegistry` and traced |
| 5. Memory & intelligence | Short-term memory, long-term memory (SQLite), Claude LLM client | Session trace and handoffs; lessons, escalation and PRD diff; optional LLM with rule-based fallback |
| 6. Storage | `data/` | Memory DB, uploads, traces, reports (git-ignored) |

### Workflow

![Workflow: PRD → Agent 1 ⇄ Agent 2 → final test cases, with short- and long-term memory](docs/workflow.png)

<details>
<summary>Workflow source (Mermaid)</summary>

```mermaid
flowchart TD
    IN["PRD upload (PDF / DOCX / DOC / TXT) or typed text"] --> DR[document_reader: validate + extract]
    DR --> RE["requirement_extractor + ambiguity_checker<br/>REQ-001… · Functional / Non-functional · Clear / Assumptions / Needs clarification"]
    RE --> A1

    subgraph A1["Agent 1 — Test-Generation Agent"]
        G1["first pass: what the PRD states<br/>+ techniques learned from memory"]
        G2["fix gaps: write missing test cases,<br/>update tests, merge duplicates"]
    end
    subgraph A2["Agent 2 — Coverage-Gap Analysis Agent"]
        R1["QA checklist: EP, BVA, validation,<br/>error handling, security"]
        R2["duplicate_detector · ambiguity review"]
    end

    A1 -- "test cases" --> A2
    A2 -- "gaps (Gap ID, Req ID, missing scenario, reason, suggested coverage)" --> A1
    A2 -- "no actionable gaps left" --> OUT["Final consolidated test cases<br/>+ open clarifications<br/>(UI table, Excel / CSV / JSON)"]

    MEM[("Long-term memory (SQLite)<br/>runs · requirements · gaps → lessons")]
    STM["Short-term memory<br/>tool calls + handoffs per run"]
    A1 <--> MEM
    A2 <--> MEM
    A1 --> STM
    A2 --> STM
```

</details>

## 4. Workflow and agent roles

| Step | Who | What happens |
|---|---|---|
| 1. PRD input | System | Accepts PDF, DOCX, DOC, TXT/MD or typed text. Checks type, size, file signature, encryption and empty content, then extracts the text. Tables keep their *Title / Requirement / Acceptance criteria* columns. |
| 2. Requirement analysis | Agent 1 + tools | Keeps the PRD's own IDs (REQ-001, NFR-003 …), or assigns REQ-001… when the PRD has none. Scope, out-of-scope, actors and flows are context, not requirements, and **nothing is invented**. Each requirement is Functional or Non-functional and Clear, *Testable with assumptions* or *Needs clarification*, with the vague words quoted. CLAR-xxx items in the PRD are kept as clarifications. |
| 3. Test generation | **Agent 1** | Writes test cases with **Test Case ID, Requirement ID, Title, Scenario, Preconditions, Steps, Test Data, Expected Result, Test Type, Priority** (plus origin and any assumption). No test is written for a requirement that needs clarification. |
| 4. Coverage-gap analysis | **Agent 2** | Independently checks every requirement for uncovered requirements and for missing positive, negative, boundary, validation, error-handling and security scenarios. It also finds duplicate or overlapping test cases and ambiguous wording. Every gap has a **Gap ID, Requirement ID, Missing scenario, Reason and Suggested coverage**. |
| 5. Feedback | Agent 2 → Agent 1 | Agent 1 writes the missing test cases, adds message checks to the existing rejection tests, and merges duplicates. |
| 6. Verification | Agent 2 | Reviews again (up to `TAAS_FEEDBACK_ROUNDS` rounds) until no actionable gap is left. |
| 7. Output | System | Final consolidated test cases, the gap log with how each gap was resolved, and open clarifications. Exportable as Excel / CSV / JSON. |

**Why the gaps are never generic.** Agent 2 derives each check from the requirement's own facts: the field, the limit, the values. A real example from [run 1](docs/sample_outputs/report_run1_no_lessons.md):

| Gap ID | Req | Category | Missing scenario | Reason | Suggested coverage |
|---|---|---|---|---|---|
| GAP-001 | REQ-002 | Missing validation | Submit with Email address = '   ' (whitespace only) | REQ-002 makes Email address mandatory; whitespace-only input is the classic way to bypass a 'not empty' check. Existing test cases for REQ-002: TC-002-01. | Validation test 'Email address contains only spaces' with Email address = '   ' (3 spaces); Password = Secure@123. Expected: treated as empty, rejected with the Email address validation message. |
| GAP-010 | REQ-009 | Missing boundary | 4 wrong passwords, then the correct password | REQ-009 sets a threshold; the value just below it (4) must still allow login, otherwise users are locked out early. | Boundary test '4 failed attempts do not restrict the account'. Expected: login succeeds. |
| GAP-011 | NFR-003 | Ambiguous requirement | NFR-003 wording 'user-friendly' has no measurable pass/fail criterion | A tester cannot decide pass or fail for 'user-friendly'. | Ask the product owner: define measurable usability acceptance criteria. |

## 5. Tools (custom, called by the agents)

| Tool | Used by | Purpose |
|---|---|---|
| [`document_reader`](src/taas_pipeline/tools/document_reader.py) | System | Validates the upload. Extracts text from PDF (pypdf), DOCX (python-docx), DOC (Word 97-2003 binary via olefile, so Word doesn't need to be installed), TXT/MD and typed text. |
| [`requirement_extractor`](src/taas_pipeline/tools/requirement_extractor.py) | Agent 1 | Requirements, IDs, type, category, acceptance criteria, priority, and the testable facts (fields, limits, formats, states …) |
| [`ambiguity_checker`](src/taas_pipeline/tools/ambiguity_checker.py) | Agent 1, Agent 2 | Quotes untestable wording ("fast", "appropriate", "X or Y" outcomes, unconfirmed values) and states the question |
| [`qa_techniques`](src/taas_pipeline/tools/qa_techniques.py) | Agent 2 (checklist), Agent 1 (learned techniques) | Equivalence partitioning, boundary value analysis, validation, error guessing, security checks, specific to each requirement |
| [`test_case_builder`](src/taas_pipeline/tools/test_case_builder.py) | Agent 1 | Builds complete test cases (preconditions, steps, data, expected result, type, priority, IDs) |
| [`duplicate_detector`](src/taas_pipeline/tools/duplicate_detector.py) | Agent 2 | Finds duplicate (same steps, data and expectation) and overlapping (same steps and data) test cases |
| [`exporter`](src/taas_pipeline/tools/exporter.py) | System | Excel (4 sheets), CSV, JSON |

Every call goes through [`ToolRegistry`](src/taas_pipeline/tools/registry.py) and is recorded in the session trace.

## 6. Memory

| | Short-term ([`short_term_memory.py`](src/taas_pipeline/memory/short_term_memory.py)) | Long-term ([`long_term_memory.py`](src/taas_pipeline/memory/long_term_memory.py)) |
|---|---|---|
| Scope | One run | All runs (SQLite) |
| Holds | Tool calls, agent messages, Agent 1 ⇄ Agent 2 handoffs | Runs, requirements, every gap with category and status |
| Changes behaviour by | — | **Lessons learned:** the gap categories Agent 2 found in Agent 1's first pass are applied by Agent 1 up front next time. **Escalation:** clarifications still unresolved for the same PRD go from Low/Medium to **High**. **PRD change detection:** requirements added, removed or changed since the last upload. |

**Evidence** (real runs of [`login_prd.docx`](requirements/login_prd.docx), see [`docs/sample_outputs/`](docs/sample_outputs/)):

| Run | Agent 1 first pass | Agent 2 actionable gaps in round 1 | Round-1 checklist coverage |
|---|---|---|---|
| 1 (empty memory) | 12 test cases | **10** (validation, boundary, error handling, security) | 60% |
| 2 (4 lessons applied) | 21 test cases | **0** | 100% |
| Same PRD with `--no-memory` | 12 test cases | **10** | 60% |

## 7. Track alignment (CBU TAAS)

The sample PRDs are telecom QA scenarios:
- [`cbu_telecom_prd`](requirements/cbu_telecom_prd.md) (also as `.docx` and `.pdf`): SMS length limit (160 characters), MSISDN 10–15 digits, unknown subscriber, delivery status, bearer token, billing amount > 0, insufficient balance, balance enquiry, invalid login, and a vague "should feel fast" requirement.
- [`login_prd.docx`](requirements/login_prd.docx): customer-portal login with required fields, email format, credentials, locked accounts, protected pages, session reuse after logout, lockout after 5 failures, a 3-second response target, keyboard accessibility and a vague usability requirement.

## 8. Installation

You need Python 3.10+ and git.
```powershell
git clone https://github.com/Nandhinithendayutham/thinkpalm-agentai-nandhini-Capstone-Sandbox.git
cd thinkpalm-agentai-nandhini-Capstone-Sandbox
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass   # Windows, if activation is blocked
.\.venv\Scripts\Activate.ps1                                  # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env                                        # macOS/Linux: cp .env.example .env
```
To use Claude, set `ANTHROPIC_API_KEY` in `.env`. If it's empty, the agents run in offline (rule-based) mode with the same tools. The key is read only from `.env`, which is git-ignored.

## 9. Usage

**UI**
```powershell
streamlit run ui/app.py
```
It has six sections: **1 PRD input** (upload or type) · **2 Requirements** · **3 Agent collaboration** (rounds, handoffs, tool calls, lessons applied) · **4 Coverage gaps** · **5 Final test cases** (filters plus Excel/CSV/JSON download) · **6 Memory** (runs, lessons, before/after).

**CLI**
```powershell
taas analyze requirements/login_prd.docx                       # full workflow
taas analyze requirements/cbu_telecom_prd.pdf --export xlsx    # PDF input, Excel export
taas analyze --text "REQ-001: The SMS message must not exceed 160 characters."
taas analyze requirements/login_prd.docx --no-memory           # without long-term memory
taas demo requirements/login_prd.docx --runs 2                 # memory effect, then a no-memory comparison
taas memory show | lessons | compare 1 2 | reset --yes
taas report 1
```

## 10. Sample input and output

**Input** ([`login_prd.docx`](requirements/login_prd.docx), table row):
`REQ-009 | Repeated failures | After 5 failed login attempts the account shall be temporarily restricted. | Further attempts are blocked for 15 minutes.`

**Agent 1, first pass:** `TC-009-01` (Security, High): *Login restricted after 5 failed attempts.* Steps: open the login page → wrong password 5 times → try again. Expected: further attempts are temporarily restricted.

**Agent 2:** `GAP-010` (Missing boundary): *4 wrong passwords, then the correct password*. The value just below the threshold must still allow login.

**Agent 1, feedback round:** `TC-009-02` (Boundary, Medium): *4 failed attempts do not restrict the account*, origin "Agent 1 - from GAP-010".

Full outputs: [run 1 report](docs/sample_outputs/report_run1_no_lessons.md) · [run 2 report](docs/sample_outputs/report_run2_with_lessons.md) · [Excel export](docs/sample_outputs/final_test_cases_login_prd.xlsx) · [agent trace](docs/sample_outputs/run1_agent_trace.json).

## 11. Screenshots

| PRD input | Requirements | Agent collaboration |
|---|---|---|
| ![](docs/screenshots/1_prd_input.png) | ![](docs/screenshots/2_requirements.png) | ![](docs/screenshots/3_agents.png) |

| Coverage gaps | Final test cases | Memory |
|---|---|---|
| ![](docs/screenshots/4_gaps.png) | ![](docs/screenshots/5_test_cases.png) | ![](docs/screenshots/6_memory.png) |

## 12. Project structure

```
├── requirements/               # sample PRDs (.md, .docx, .pdf) + make_samples.py
├── src/taas_pipeline/
│   ├── agents/                 # test_generation_agent.py (Agent 1), coverage_gap_agent.py (Agent 2), base.py
│   ├── pipeline/orchestrator.py
│   ├── tools/                  # document_reader, requirement_extractor, ambiguity_checker, qa_techniques,
│   │                           # test_case_builder, duplicate_detector, exporter, registry
│   ├── memory/                 # short_term_memory.py, long_term_memory.py
│   ├── llm/client.py           # Claude tool-use loop with error handling and offline fallback
│   ├── models.py               # Requirement, TestCase, Gap, AnalysisResult (Pydantic)
│   ├── reporting.py            # markdown report
│   └── cli.py                  # `taas` CLI
├── ui/app.py                   # Streamlit UI
├── tests/unit/                 # document reading, extraction, agents, memory, pipeline, exports
├── docs/                       # architecture.png, workflow.png, architecture.mmd, sample_outputs/, screenshots/
└── .github/workflows/ci.yml    # lint + tests + CLI run
```

## 13. Tests and quality

```powershell
pytest                                   # 19 tests: every input format, both agents, feedback loop, memory, exports
ruff check src tests ui requirements
```

Quality measures:
- Pydantic models for everything the agents exchange.
- Every tool call is traced.
- Claude errors and refusals fall back to the rule-based tools.
- Claude output is validated before use.
- Uploads are validated (type, signature, size, encryption, empty content).

## 14. Limitations

- **Offline mode** uses rules: regex requirement parsing and a QA-technique checklist. It works best on PRDs written as clear, ID'd statements. **Claude mode** (`ANTHROPIC_API_KEY`) handles free-form PRDs better, and the tools and validation are the same.
- Scanned (image-only) PDFs are rejected. OCR is not included.
- Test cases are designed, not executed, by design.
