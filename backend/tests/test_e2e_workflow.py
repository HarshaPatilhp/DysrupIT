import hashlib

from tests.conftest import auth_headers


def test_complete_11_step_demonstration_workflow(client):
    """End-to-end verification of the 11-step TOI + Forensics + OSINT + Reporting workflow."""
    # Step 1: Login as investigator
    inv_hdrs = auth_headers(client, "investigator", "Investigator!2026")

    # Step 2: Create a new synthetic investigation
    inv_res = client.post(
        "/api/investigations",
        json={
            "title": "[E2E DEMO] Synthetic Domain Spoofing & CSV Audit",
            "description": "End-to-end verification case integrating forensics, custody, OSINT, and reporting.",
            "category": "Cyber & Fraud Incident",
            "priority": "HIGH",
            "status": "Active",
            "is_synthetic": True,
        },
        headers=inv_hdrs,
    )
    assert inv_res.status_code == 201
    case_id = inv_res.json()["id"]

    # Step 3 & 4: Register synthetic evidence file & verify SHA-256 hash
    sample_csv = (
        "timestamp,src_ip,target_domain,action\n"
        "2026-12-01T10:00:00Z,203.0.113.45,meridian-pay-billing.example,LOGIN\n"
    ).encode("utf-8")
    expected_sha = hashlib.sha256(sample_csv).hexdigest()

    ev_res = client.post(
        "/api/evidence",
        data={
            "investigation_id": str(case_id),
            "category": "Structured Data",
            "description": "Synthetic E2E gateway CSV log",
            "source_info": "Synthetic E2E Collector",
        },
        files={"file": ("e2e_sample.csv", sample_csv, "text/csv")},
        headers=inv_hdrs,
    )
    assert ev_res.status_code == 201
    ev_id = ev_res.json()["id"]
    assert ev_res.json()["sha256_hash"] == expected_sha

    # Step 5: Examine supported metadata
    exam_res = client.post(
        f"/api/forensics/evidence/{ev_id}/examine",
        json={
            "status": "Completed",
            "examiner_observations": "CSV contains synthetic reference to meridian-pay-billing.example.",
            "summary": "CSV headers and indicator extraction verified.",
        },
        headers=inv_hdrs,
    )
    assert exam_res.status_code == 200
    assert exam_res.json()["extracted_metadata"]["data_row_count"] == 1
    assert "203.0.113.45" in exam_res.json()["automated_indicators"]["ipv4_addresses"]

    # Step 6: View Chain of Custody record
    coc_res = client.get(f"/api/chain-of-custody?evidence_id={ev_id}", headers=inv_hdrs)
    assert coc_res.status_code == 200
    event_types = {e["event_type"] for e in coc_res.json()}
    assert {"REGISTERED", "INTEGRITY_VERIFIED", "EXAMINED"}.issubset(event_types)

    # Step 7 & 8: Record a real manual OSINT finding (live outbound queries disabled in offline test suite)
    osint_res = client.post(
        "/api/osint/findings/manual",
        json={
            "investigation_id": case_id,
            "source_name": "Public Domain Registry",
            "source_url": "https://example.org/rdap/meridian-pay-billing",
            "title": "Public Registry Observation",
            "retrieved_info": "Manual public record referencing meridian-pay-billing.example and 203.0.113.45.",
        },
        headers=inv_hdrs,
    )
    assert osint_res.status_code == 201
    finding_id = osint_res.json()["id"]

    # Step 9: Associate finding with evidence & verify
    link_res = client.post(
        f"/api/osint/findings/{finding_id}/link-evidence",
        json={"evidence_id": ev_id, "link_rationale": "E2E domain correlation."},
        headers=inv_hdrs,
    )
    assert link_res.status_code == 200

    # Step 10: Generate investigation report
    rpt_res = client.post(
        "/api/reports",
        json={"investigation_id": case_id, "format": "PDF", "include_unverified": True},
        headers=inv_hdrs,
    )
    assert rpt_res.status_code == 201

    # Step 11: Review unified workspace & complete investigation timeline
    ws_res = client.get(f"/api/investigations/{case_id}/workspace", headers=inv_hdrs)
    assert ws_res.status_code == 200
    ws = ws_res.json()
    assert len(ws["evidence"]) == 1
    assert len(ws["forensic_examinations"]) == 1
    assert len(ws["osint_findings"]) >= 1
    assert len(ws["reports"]) == 1
    domains = {t["domain"] for t in ws["timeline"]}
    assert {"INVESTIGATION", "CUSTODY", "FORENSIC", "OSINT", "REPORT"}.issubset(domains)
