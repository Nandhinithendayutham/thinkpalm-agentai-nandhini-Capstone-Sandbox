# QA test design report - run 2

- PRD: **login_prd.docx**  |  Mode: **offline**  |  Long-term memory: **on**
- Requirements: **12**  |  Final test cases: **21**  |  Gaps found: **1** (resolved 0, open 1)

## Rounds
| Round | Test cases added | Updated | Merged | Gaps found | Actionable | Checklist coverage |
|---|---|---|---|---|---|---|
| 1 | 21 | 0 | 0 | 1 | 0 | 100.0% |

**Lessons from memory applied by Agent 1:**
- Missing boundary: apply boundary value analysis (Agent 2 found these in 1 earlier run(s))
- Missing error handling: apply error-message and failure handling checks (Agent 2 found these in 1 earlier run(s))
- Missing security: apply security checks (Agent 2 found these in 1 earlier run(s))
- Missing validation: apply per-field input validation (Agent 2 found these in 1 earlier run(s))

## Requirements
| ID | Type | Category | Title | Status |
|---|---|---|---|---|
| REQ-001 | Functional | Authentication | Login page | Clear |
| REQ-002 | Functional | Authentication | Required fields | Clear |
| REQ-003 | Functional | Validation | Email format | Clear |
| REQ-004 | Functional | Session | Successful login | Clear |
| REQ-005 | Functional | Authentication | Invalid credentials | Clear |
| REQ-006 | Functional | Account status | Locked account | Clear |
| REQ-007 | Functional | Authorization | Protected access | Clear |
| REQ-008 | Functional | Session | Post-logout access | Clear |
| REQ-009 | Functional | Authentication | Repeated failures | Clear |
| NFR-001 | Non-functional | Performance | Performance | Clear |
| NFR-002 | Non-functional | Accessibility | Accessibility | Clear |
| NFR-003 | Non-functional | Usability | Usability | Needs clarification |

## Coverage gaps (Agent 2)
| Gap | Round | Req | Category | Missing scenario | Reason | Suggested coverage | Status |
|---|---|---|---|---|---|---|---|
| GAP-001 | 1 | NFR-003 | Ambiguous requirement | NFR-003 wording 'user-friendly' has no measurable pass/fail criterion | NFR-003 says "Error messages should be user-friendly.". A tester cannot decide pass or fail for 'user-friendl… | Ask the product owner: (1) user-friendly: Define measurable usability acceptance criteria (task success rate,… | Needs product owner |

## Final consolidated test cases (21)
| ID | Req | Title | Type | Priority | Test data | Expected result | Origin |
|---|---|---|---|---|---|---|---|
| TC-001-01 | REQ-001 | Login page works as specified | Positive | High |  | The page is displayed. | Agent 1 - initial |
| TC-002-01 | REQ-002 | All mandatory fields left empty | Validation | Medium | Email address: (empty); Password: (empty) | Submission is rejected; a validation message is shown for each mandatory field.… | Agent 1 - initial |
| TC-002-02 | REQ-002 | Email address empty, other fields valid | Validation | Medium | Email address: (empty); Password: Secure@123 | Submission is rejected with a validation message for Email address; nothing is … | Agent 1 - initial (lesson: Missing validation) |
| TC-002-03 | REQ-002 | Email address contains only spaces | Validation | Low | Email address: '   ' (3 spaces); Password: Secure@123 | Treated as empty: rejected with the Email address validation message. | Agent 1 - initial (lesson: Missing validation) |
| TC-002-04 | REQ-002 | Password empty, other fields valid | Validation | Medium | Email address: asha.menon@cbu.example; Password: (empty) | Submission is rejected with a validation message for Password; nothing is proce… | Agent 1 - initial (lesson: Missing validation) |
| TC-002-05 | REQ-002 | Password contains only spaces | Validation | Low | Email address: asha.menon@cbu.example; Password: '   ' (3 s… | Treated as empty: rejected with the Password validation message. | Agent 1 - initial (lesson: Missing validation) |
| TC-003-01 | REQ-003 | Email without @ is rejected | Validation | Medium | Email address: asha.menon.cbu.example | Rejected with an email-format validation message before authentication is attem… | Agent 1 - initial |
| TC-003-02 | REQ-003 | Email without domain is rejected | Validation | Medium | Email address: asha.menon@ | Rejected with an email-format validation message before authentication is attem… | Agent 1 - initial (lesson: Missing validation) |
| TC-003-03 | REQ-003 | Email with a space is rejected | Validation | Medium | Email address: asha menon@cbu.example | Rejected with an email-format validation message before authentication is attem… | Agent 1 - initial (lesson: Missing validation) |
| TC-004-01 | REQ-004 | Successful login - valid input is accepted | Positive | High | Email address: asha.menon@cbu.example; Password: Secure@123 | A session is created. | Agent 1 - initial |
| TC-004-02 | REQ-004 | Injection strings in the login fields are rejected safely | Security | High | Email address: ' OR '1'='1; Password: <script>alert(1)</scr… | Login fails with the normal validation/credential message; no error details, no… | Agent 1 - initial (lesson: Missing security) |
| TC-005-01 | REQ-005 | Correct email with wrong password is rejected | Negative | High | Email address: asha.menon@cbu.example; Password: Wrong@999 | Login is rejected with a generic error message; user stays signed out. The erro… | Agent 1 - initial |
| TC-005-02 | REQ-005 | Wrong password and unknown email give an identical message | Security | High | Attempt 1: asha.menon@cbu.example / Wrong@999; Attempt 2: n… | Both attempts show exactly the same message, so the response does not reveal wh… | Agent 1 - initial |
| TC-006-01 | REQ-006 | Locked account cannot log in | Negative | High | Email address: locked.user@cbu.example; Password: Secure@123 | Login is rejected with an account-status message; no session is created. | Agent 1 - initial |
| TC-007-01 | REQ-007 | Protected resource without a session is refused | Negative | High | Session: (none) | The request is rejected with an unauthorised response. | Agent 1 - initial |
| TC-007-02 | REQ-007 | Tampered or expired session token is refused | Security | High | Session: tampered token (last 4 characters changed) | Access is refused exactly as for a missing session. | Agent 1 - initial (lesson: Missing security) |
| TC-008-01 | REQ-008 | Session cannot be reused after logout | Security | High | Email address: asha.menon@cbu.example; Password: Secure@123 | Request is rejected or redirected to login: the old session is invalid. | Agent 1 - initial |
| TC-009-01 | REQ-009 | Login restricted after 5 failed attempts | Security | High | Email address: asha.menon@cbu.example; Wrong password: Wron… | Further attempts are temporarily restricted; the user is told to try later or c… | Agent 1 - initial |
| TC-009-02 | REQ-009 | 4 failed attempts do not restrict the account | Boundary | Medium | Email address: asha.menon@cbu.example; Failed attempts: 4 | Login succeeds: the restriction starts only at the threshold, and the counter r… | Agent 1 - initial (lesson: Missing boundary) |
| TC-NFR001-01 | NFR-001 | Response within 3 seconds | Performance | Medium | Target: <= 3 s | 95th percentile response time <= 3 seconds. | Agent 1 - initial |
| TC-NFR002-01 | NFR-002 | Login form is fully usable with keyboard and screen reader | Accessibility | Low | Tool: keyboard + NVDA screen reader | Every control is reachable in a logical order, has a visible focus and an annou… | Agent 1 - initial |

## Open clarifications for the product owner
- **NFR-003** NFR-003 wording 'user-friendly' has no measurable pass/fail criterion: (1) user-friendly: Define measurable usability acceptance criteria (task success rate, steps, time). _(priority High)_
- CLAR-001: The lockout duration after the restriction is not confirmed. _(from the PRD)_

## Memory insights
- Agent 1 applied lessons from memory before Agent 2's review: Missing boundary (1 run(s)), Missing error handling (1 run(s)), Missing security (1 run(s)), Missing validation (1 run(s))
- 1 clarification(s) escalated to High: unresolved in earlier runs of this PRD.
- Same requirements as run 1 (no PRD changes).

## Agent handoffs
