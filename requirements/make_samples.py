"""Builds the sample PRDs used in the demo and tests.

Run:  python requirements/make_samples.py
  cbu_telecom_prd.docx  - Word table + bullet list + plain sentences (SMS and billing)
  login_prd.docx        - Word table with Title / Requirement / Acceptance criteria columns (portal login)
  cbu_telecom_prd.pdf   - the markdown PRD as a text PDF (written with the tiny PDF writer below)
"""

from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).resolve().parent


def minimal_pdf(lines: list[str]) -> bytes:
    """A small, valid text PDF (Helvetica, A4, 55 lines per page). No extra dependency needed."""
    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)").encode("latin-1", "replace").decode(
            "latin-1")

    pages = [lines[i:i + 55] for i in range(0, max(len(lines), 1), 55)] or [[]]
    objects: list[str] = []
    page_ids = []
    for chunk in pages:
        content = "BT /F1 10 Tf 50 800 Td 14 TL " + " ".join(f"({esc(line)}) Tj T*" for line in chunk) + " ET"
        objects.append(f"<< /Length {len(content.encode('latin-1'))} >>\nstream\n{content}\nendstream")
        content_id = len(objects) + 3
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {content_id} 0 R "
                       f"/Resources << /Font << /F1 3 0 R >> >> >>")
        page_ids.append(len(objects) + 3)
    header = ["<< /Type /Catalog /Pages 2 0 R >>",
              f"<< /Type /Pages /Kids [{' '.join(f'{i} 0 R' for i in page_ids)}] /Count {len(page_ids)} >>",
              "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    body, offsets = b"%PDF-1.4\n", []
    for n, obj in enumerate(header + objects, 1):
        offsets.append(len(body))
        body += f"{n} 0 obj\n{obj}\nendobj\n".encode("latin-1")
    xref = len(body)
    body += f"xref\n0 {len(offsets) + 1}\n0000000000 65535 f \n".encode()
    body += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    body += f"trailer\n<< /Size {len(offsets) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return body


def build_telecom_docx(path: Path) -> None:
    from docx import Document

    doc = Document()
    doc.add_heading("PRD - CBU Messaging & Prepaid Billing APIs (v1.2)", 0)
    doc.add_paragraph("The CBU platform lets enterprise customers send SMS to subscribers and charge prepaid "
                      "balances. This document lists the acceptance requirements for release 1.2.")
    doc.add_heading("Messaging (SMS Gateway)", level=1)
    table = doc.add_table(rows=1, cols=3)
    table.style = "Table Grid"
    for cell, text in zip(table.rows[0].cells, ("ID", "Requirement", "Priority"), strict=True):
        cell.text = text
    for row in [
        ("REQ-001", "A valid send-SMS request returns a response that includes message_id and status QUEUED.", "High"),
        ("REQ-002", "The SMS message must not exceed 160 characters.", "High"),
        ("REQ-003", "Sending an SMS to an unknown subscriber number must be rejected.", "Medium"),
        ("REQ-004", "The recipient MSISDN of an SMS must be 10 to 15 digits.", "Medium"),
        ("REQ-005", "The delivery status of a sent message can be queried; an unknown message id returns not "
                    "found.", "Low"),
        ("REQ-006", "Sending an SMS requires a valid bearer token.", "High"),
    ]:
        for cell, text in zip(table.add_row().cells, row, strict=True):
            cell.text = text
    doc.add_heading("Prepaid billing", level=1)
    doc.add_paragraph("REQ-007: The charge amount must be greater than 0.", style="List Bullet")
    doc.add_paragraph("REQ-008: A charge that exceeds the available balance must be rejected with insufficient "
                      "balance.", style="List Bullet")
    doc.add_paragraph("REQ-009: A balance enquiry for a valid subscriber returns the balance and currency.",
                      style="List Bullet")
    doc.add_heading("Authentication", level=1)
    doc.add_paragraph("REQ-010: Login with invalid credentials must fail.")
    doc.add_paragraph("REQ-011: The platform should feel fast for enterprise customers.")
    doc.save(path)


def build_login_docx(path: Path) -> None:
    from docx import Document

    doc = Document()
    doc.add_heading("PRD - CBU Customer Portal Login (v1.0)", 0)
    doc.add_paragraph("Enterprise customers sign in to the CBU self-care portal with email and password.")
    doc.add_heading("Functional requirements", level=1)
    table = doc.add_table(rows=1, cols=4)
    table.style = "Table Grid"
    for cell, text in zip(table.rows[0].cells, ("Requirement ID", "Title", "Requirement", "Acceptance Criteria"),
                          strict=True):
        cell.text = text
    for row in [
        ("REQ-001", "Login page", "The application shall provide a login page.", "The page is displayed."),
        ("REQ-002", "Required fields", "Email address and password shall be mandatory.",
         "Submitting with an empty field is rejected with a validation message."),
        ("REQ-003", "Email format", "The application shall validate the email format.",
         "A malformed email address is rejected with a validation message."),
        ("REQ-004", "Successful login", "The application shall authenticate a registered, active user with the "
                                        "correct email address and password.", "A session is created."),
        ("REQ-005", "Invalid credentials", "Login attempts with an incorrect email or password shall be rejected.",
         "The error message shall not reveal whether the email exists."),
        ("REQ-006", "Locked account", "The application shall prevent a locked account from logging in.",
         "The user is informed the account is locked."),
        ("REQ-007", "Protected access", "The application shall prevent unauthenticated users from accessing "
                                        "protected pages.", "The request is rejected with an unauthorised response."),
        ("REQ-008", "Post-logout access", "A user shall not be able to reuse an invalidated session after logout.",
         "The request is rejected."),
        ("REQ-009", "Repeated failures", "After 5 failed login attempts the account shall be temporarily restricted.",
         "Further attempts are blocked for 15 minutes."),
    ]:
        for cell, text in zip(table.add_row().cells, row, strict=True):
            cell.text = text
    doc.add_heading("Non-functional requirements", level=1)
    doc.add_paragraph("NFR-001 - Performance: The login request should complete within 3 seconds.", style="List Bullet")
    doc.add_paragraph("NFR-002 - Accessibility: Login controls shall be usable with keyboard navigation.",
                      style="List Bullet")
    doc.add_paragraph("NFR-003 - Usability: Error messages should be user-friendly.", style="List Bullet")
    doc.add_heading("Clarifications", level=1)
    doc.add_paragraph("CLAR-001: The lockout duration after the restriction is not confirmed.", style="List Bullet")
    doc.save(path)


if __name__ == "__main__":
    build_telecom_docx(HERE / "cbu_telecom_prd.docx")
    build_login_docx(HERE / "login_prd.docx")
    lines = (HERE / "cbu_telecom_prd.md").read_text(encoding="utf-8").splitlines()
    (HERE / "cbu_telecom_prd.pdf").write_bytes(minimal_pdf(lines))
    print("Wrote cbu_telecom_prd.docx, login_prd.docx, cbu_telecom_prd.pdf in", HERE)
