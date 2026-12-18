from tests.conftest import auth_headers


def test_report_generation_pdf_and_csv_and_audit_logs(client):
    inv_hdrs = auth_headers(client, "investigator", "Investigator!2026")
    admin_hdrs = auth_headers(client, "admin", "AdminPass!2026")

    invs = client.get("/api/investigations", headers=inv_hdrs).json()
    case_id = next(i["id"] for i in invs if i["investigation_code"] == "TOI-2026-0001")

    pdf_rpt = client.post(
        "/api/reports",
        json={"investigation_id": case_id, "format": "PDF", "include_unverified": True},
        headers=inv_hdrs,
    )
    assert pdf_rpt.status_code == 201
    pdf_id = pdf_rpt.json()["id"]
    pdf_dl = client.get(f"/api/reports/{pdf_id}/download", headers=inv_hdrs)
    assert pdf_dl.status_code == 200
    assert pdf_dl.content.startswith(b"%PDF-")

    csv_rpt = client.post(
        "/api/reports",
        json={"investigation_id": case_id, "format": "CSV", "include_unverified": True},
        headers=inv_hdrs,
    )
    assert csv_rpt.status_code == 201
    csv_dl = client.get(f"/api/reports/{csv_rpt.json()['id']}/download", headers=inv_hdrs)
    assert csv_dl.status_code == 200
    assert "EVIDENCE_REGISTER" in csv_dl.text
    assert "OSINT_FINDING" in csv_dl.text

    # Audit log contains report generation events
    audits = client.get("/api/audit-logs?action=REPORT_GENERATED", headers=admin_hdrs)
    assert audits.status_code == 200
    assert len(audits.json()) >= 2
