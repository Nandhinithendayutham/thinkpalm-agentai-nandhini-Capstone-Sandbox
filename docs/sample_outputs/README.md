# Sample outputs: real evidence

Every file was produced by the pipeline from `requirements/login_prd.docx` (offline mode), starting with an
empty memory:

```
taas demo requirements/login_prd.docx --runs 2
taas analyze requirements/login_prd.docx --export xlsx --out final_test_cases_login_prd.xlsx
taas memory compare 1 2
```

| File | What it shows |
|---|---|
| [`report_run1_no_lessons.md`](report_run1_no_lessons.md) | Run 1: Agent 1's first pass, Agent 2's specific gaps (Gap ID, requirement, missing scenario, reason, suggested coverage), Agent 1's fixes and the final consolidated test cases |
| [`report_run2_with_lessons.md`](report_run2_with_lessons.md) | Run 2: Agent 1 applied the lessons from memory, so Agent 2's first review found no actionable gaps |
| [`memory_compare_run1_vs_run2.json`](memory_compare_run1_vs_run2.json) | Before/after: Agent 1 first-pass test cases (12 → 21), Agent 2 round-1 gaps by category, lessons applied |
| [`memory_snapshot.json`](memory_snapshot.json) | Long-term memory: runs and lessons learned |
| [`run1_agent_trace.json`](run1_agent_trace.json) | Short-term memory: every tool call and the Agent 2 → Agent 1 → Agent 2 handoffs |
| [`final_test_cases_login_prd.xlsx`](final_test_cases_login_prd.xlsx) | Excel export: Final Test Cases, Coverage Gaps, Requirements, PRD Clarifications |

Screenshots of the UI are in [`../screenshots/`](../screenshots/).
