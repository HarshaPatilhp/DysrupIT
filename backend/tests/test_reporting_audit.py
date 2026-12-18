from tests.conftest import auth_headers


def test_report_generation_pdf_and_csv_and_audit_logs(client):
    inv_hdrs = auth_headers(client, "investigator", "Investigator!2026")
    admin_hdrs = auth_headers(client, "admin", "AdminPass!2026")

    case = client.post(
        "/api/investigations",
        json={"title": "Reporting Audit Case", "description": "Test PDF and CSV report generation"},
        headers=inv_hdrs,
    ).json()
    case_id = case["id"]
    client.post(
        "/api/evidence",
        data={"investigation_id": str(case_id), "category": "Log / Text", "description": "Report log", "source_info": "Test"},
        files={"file": ("report_log.txt", b"2026-12-10T12:00:00Z Report test entry", "text/plain")},
        headers=inv_hdrs,
    )
    client.post(
        "/api/osint/findings/manual",
        json={
            "investigation_id": case_id,
            "source_name": "Public Notice",
            "source_url": "https://example.org/notice",
            "title": "Report OSINT Entry",
            "retrieved_info": "Manual public notice for report.",
        },
        headers=inv_hdrs,
    )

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
