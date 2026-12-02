# QA test design report - run 1

- PRD: **login_prd.docx**  |  Mode: **offline**  |  Long-term memory: **on**
- Requirements: **12**  |  Final test cases: **19**  |  Gaps found: **11** (resolved 10, open 1)

## Rounds
| Round | Test cases added | Updated | Merged | Gaps found | Actionable | Checklist coverage |
|---|---|---|---|---|---|---|
| 1 | 12 | 0 | 0 | 11 | 10 | 60.0% |
| 2 | 7 | 3 | 0 | 0 | 0 | 100.0% |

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
| GAP-001 | 1 | REQ-002 | Missing validation | Submit with Email address = '   ' (whitespace only) | REQ-002 makes Email address mandatory; whitespace-only input is the classic way to bypass a 'not empty' check… | Validation test 'Email address contains only spaces' with Email address = '   ' (3 spaces); Password = Secure… | Resolved -> TC-002-02 |
| GAP-002 | 1 | REQ-002 | Missing validation | Submit with Password = '   ' (whitespace only) | REQ-002 makes Password mandatory; whitespace-only input is the classic way to bypass a 'not empty' check. Exi… | Validation test 'Password contains only spaces' with Email address = asha.menon@cbu.example; Password = '   '… | Resolved -> TC-002-03 |
| GAP-003 | 1 | REQ-002 | Missing error handling | Repeat 'Submit with every mandatory field empty' and check the exact … | REQ-002 expects a message on rejection ("Submitting with an empty field is rejected with a validation message… | Error Handling test 'Error message shown when: all mandatory fields left empty' with Email address = (empty);… | Resolved -> updated TC-002-01 |
| GAP-004 | 1 | REQ-003 | Missing validation | Email address without domain: asha.menon@ | REQ-003 requires a valid email format; 'without domain' is a distinct invalid format class. Existing test cas… | Validation test 'Email without domain is rejected' with Email address = asha.menon@. Expected: Rejected with … | Resolved -> TC-003-02 |
| GAP-005 | 1 | REQ-003 | Missing validation | Email address with a space: asha menon@cbu.example | REQ-003 requires a valid email format; 'with a space' is a distinct invalid format class. Existing test cases… | Validation test 'Email with a space is rejected' with Email address = asha menon@cbu.example. Expected: Rejec… | Resolved -> TC-003-03 |
| GAP-006 | 1 | REQ-003 | Missing error handling | Repeat 'Email address without @: asha.menon.cbu.example' and check th… | REQ-003 expects a message on rejection ("A malformed email address is rejected with a validation message") bu… | Error Handling test 'Error message shown when: email without @ is rejected' with Email address = asha.menon.c… | Resolved -> updated TC-003-01 |
| GAP-007 | 1 | REQ-004 | Missing security | Email = ' OR '1'='1 ; Password = <script>alert(1)</script> | REQ-004 accepts user-supplied credentials; SQL/script injection in these fields is the first security case fo… | Security test 'Injection strings in the login fields are rejected safely' with Email address = ' OR '1'='1; P… | Resolved -> TC-004-02 |
| GAP-008 | 1 | REQ-005 | Missing error handling | Repeat 'Registered email, wrong password' and check the exact message… | REQ-005 expects a message on rejection ("The error message shall not reveal whether the email exists") but ex… | Error Handling test 'Error message shown when: correct email with wrong password is rejected' with Email addr… | Resolved -> updated TC-005-01 |
| GAP-009 | 1 | REQ-007 | Missing security | Open a protected page with a modified / expired session token | REQ-007 only tests a missing session; a forged or expired token is the realistic attack. Existing test cases … | Security test 'Tampered or expired session token is refused' with Session = tampered token (last 4 characters… | Resolved -> TC-007-02 |
| GAP-010 | 1 | REQ-009 | Missing boundary | 4 wrong passwords, then the correct password | REQ-009 sets a threshold; the value just below it (4) must still allow login, otherwise users are locked out … | Boundary test '4 failed attempts do not restrict the account' with Email address = asha.menon@cbu.example; Fa… | Resolved -> TC-009-02 |
| GAP-011 | 1 | NFR-003 | Ambiguous requirement | NFR-003 wording 'user-friendly' has no measurable pass/fail criterion | NFR-003 says "Error messages should be user-friendly.". A tester cannot decide pass or fail for 'user-friendl… | Ask the product owner: (1) user-friendly: Define measurable usability acceptance criteria (task success rate,… | Needs product owner |

## Final consolidated test cases (19)
| ID | Req | Title | Type | Priority | Test data | Expected result | Origin |
|---|---|---|---|---|---|---|---|
| TC-001-01 | REQ-001 | Login page works as specified | Positive | High |  | The page is displayed. | Agent 1 - initial |
| TC-002-01 | REQ-002 | All mandatory fields left empty | Validation | Medium | Email address: (empty); Password: (empty) | Submission is rejected; a validation message is shown for each mandatory field.… | Agent 1 - initial |
| TC-003-01 | REQ-003 | Email without @ is rejected | Validation | Medium | Email address: asha.menon.cbu.example | Rejected with an email-format validation message before authentication is attem… | Agent 1 - initial |
| TC-004-01 | REQ-004 | Successful login - valid input is accepted | Positive | High | Email address: asha.menon@cbu.example; Password: Secure@123 | A session is created. | Agent 1 - initial |
| TC-005-01 | REQ-005 | Correct email with wrong password is rejected | Negative | High | Email address: asha.menon@cbu.example; Password: Wrong@999 | Login is rejected with a generic error message; user stays signed out. The erro… | Agent 1 - initial |
| TC-005-02 | REQ-005 | Wrong password and unknown email give an identical message | Security | High | Attempt 1: asha.menon@cbu.example / Wrong@999; Attempt 2: n… | Both attempts show exactly the same message, so the response does not reveal wh… | Agent 1 - initial |
| TC-006-01 | REQ-006 | Locked account cannot log in | Negative | High | Email address: locked.user@cbu.example; Password: Secure@123 | Login is rejected with an account-status message; no session is created. | Agent 1 - initial |
| TC-007-01 | REQ-007 | Protected resource without a session is refused | Negative | High | Session: (none) | The request is rejected with an unauthorised response. | Agent 1 - initial |
| TC-008-01 | REQ-008 | Session cannot be reused after logout | Security | High | Email address: asha.menon@cbu.example; Password: Secure@123 | Request is rejected or redirected to login: the old session is invalid. | Agent 1 - initial |
| TC-009-01 | REQ-009 | Login restricted after 5 failed attempts | Security | High | Email address: asha.menon@cbu.example; Wrong password: Wron… | Further attempts are temporarily restricted; the user is told to try later or c… | Agent 1 - initial |
| TC-NFR001-01 | NFR-001 | Response within 3 seconds | Performance | Medium | Target: <= 3 s | 95th percentile response time <= 3 seconds. | Agent 1 - initial |
| TC-NFR002-01 | NFR-002 | Login form is fully usable with keyboard and screen reader | Accessibility | Low | Tool: keyboard + NVDA screen reader | Every control is reachable in a logical order, has a visible focus and an annou… | Agent 1 - initial |
| TC-002-02 | REQ-002 | Email address contains only spaces | Validation | Low | Email address: '   ' (3 spaces); Password: Secure@123 | Treated as empty: rejected with the Email address validation message. | Agent 1 - from GAP-001 |
| TC-002-03 | REQ-002 | Password contains only spaces | Validation | Low | Email address: asha.menon@cbu.example; Password: '   ' (3 s… | Treated as empty: rejected with the Password validation message. | Agent 1 - from GAP-002 |
| TC-003-02 | REQ-003 | Email without domain is rejected | Validation | Medium | Email address: asha.menon@ | Rejected with an email-format validation message before authentication is attem… | Agent 1 - from GAP-004 |
| TC-003-03 | REQ-003 | Email with a space is rejected | Validation | Medium | Email address: asha menon@cbu.example | Rejected with an email-format validation message before authentication is attem… | Agent 1 - from GAP-005 |
| TC-004-02 | REQ-004 | Injection strings in the login fields are rejected safely | Security | High | Email address: ' OR '1'='1; Password: <script>alert(1)</scr… | Login fails with the normal validation/credential message; no error details, no… | Agent 1 - from GAP-007 |
| TC-007-02 | REQ-007 | Tampered or expired session token is refused | Security | High | Session: tampered token (last 4 characters changed) | Access is refused exactly as for a missing session. | Agent 1 - from GAP-009 |
| TC-009-02 | REQ-009 | 4 failed attempts do not restrict the account | Boundary | Medium | Email address: asha.menon@cbu.example; Failed attempts: 4 | Login succeeds: the restriction starts only at the threshold, and the counter r… | Agent 1 - from GAP-010 |

## Open clarifications for the product owner
- **NFR-003** NFR-003 wording 'user-friendly' has no measurable pass/fail criterion: (1) user-friendly: Define measurable usability acceptance criteria (task success rate, steps, time). _(priority Medium)_
- CLAR-001: The lockout duration after the restriction is not confirmed. _(from the PRD)_

## Memory insights
- No lessons in memory yet: Agent 1 covered only what the PRD states literally.

## Agent handoffs
- **CoverageGapAgent -> TestGenerationAgent** (round 1): {'round': 1, 'gaps': ["GAP-001 [Missing validation] REQ-002: Submit with Email address = '   ' (whitespace only)", "GAP-002 [Missing validation] REQ-002: Submit with Password = '   ' (whitespace only)", "GAP-003 [Missing error handling] REQ-002: Repeat 'Submit with every mandatory field empty' and …
- **TestGenerationAgent -> CoverageGapAgent** (round 2): {'round': 2, 'added': 7, 'updated': 3, 'merged': 0, 'resolved': ['GAP-001 -> TC-002-02', 'GAP-002 -> TC-002-03', 'GAP-003 -> updated TC-002-01', 'GAP-004 -> TC-003-02', 'GAP-005 -> TC-003-03', 'GAP-006 -> updated TC-003-01', 'GAP-007 -> TC-004-02', 'GAP-008 -> updated TC-005-01', 'GAP-009 -> TC-007…
