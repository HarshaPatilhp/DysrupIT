"""Live HTTP 11-step demonstration verification script for TOI PoC."""
import hashlib
import os
import sys

import httpx


BASE_URL = os.environ.get("TOI_BASE_URL", "http://127.0.0.1:8000")


def main() -> int:
    with httpx.Client(base_url=BASE_URL, timeout=15.0, trust_env=False) as client:
        # 1. Login as investigator
        r = client.post("/api/auth/login", json={"username": "investigator", "password": "Investigator!2026"})
        r.raise_for_status()
        token = r.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        print("[STEP 1] Authenticated as investigator:", r.json()["user"]["full_name"])

        # 2. Create synthetic investigation
        r = client.post(
            "/api/investigations",
            json={
                "title": "[LIVE DEMO] Synthetic DNS & Invoice Spoofing Walkthrough",
                "description": "Live end-to-end verification of TOI Core, Forensic Layer, OSINT Layer, and Reporting.",
                "category": "Cyber & Fraud Incident",
                "priority": "HIGH",
                "status": "Active",
                "is_synthetic": True,
            },
            headers=headers,
        )
        r.raise_for_status()
        inv = r.json()
        inv_id = inv["id"]
        print(f"[STEP 2] Created investigation: {inv['investigation_code']} (ID={inv_id})")

        # 3 & 4. Register synthetic evidence & verify SHA-256
        payload_bytes = (
            "2026-12-02T09:11:00Z GET https://meridian-pay-billing.example/invoice/772 src=203.0.113.45 status=200\n"
        ).encode("utf-8")
        expected_sha = hashlib.sha256(payload_bytes).hexdigest()
        r = client.post(
            "/api/evidence",
            data={
                "investigation_id": str(inv_id),
                "category": "Log / Text",
                "description": "Harmless synthetic demonstration access log.",
                "source_info": "Synthetic Live Demo Script",
            },
            files={"file": ("demo_gateway_log.txt", payload_bytes, "text/plain")},
            headers=headers,
        )
        r.raise_for_status()
        ev = r.json()
        assert ev["sha256_hash"] == expected_sha
        print(f"[STEP 3-4] Registered {ev['evidence_code']} | SHA-256={ev['sha256_hash'][:24]}... (MATCH)")

        # 5. Examine supported metadata
        r = client.post(
            f"/api/forensics/evidence/{ev['id']}/examine",
            json={
                "status": "Completed",
                "examiner_observations": "Static log examination confirmed RFC 5737 test IP 203.0.113.45.",
                "summary": "Live demo forensic examination completed cleanly.",
            },
            headers=headers,
        )
        r.raise_for_status()
        exam = r.json()
        print(f"[STEP 5] Forensic Exam {exam['exam_code']} | Indicators={exam['automated_indicators']['ipv4_addresses']}")

        # 6. View Chain of Custody record
        r = client.get(f"/api/chain-of-custody?evidence_id={ev['id']}", headers=headers)
        r.raise_for_status()
        coc = r.json()
        print(f"[STEP 6] Chain of Custody entries: {[e['event_type'] for e in coc]}")

        # 7 & 8. Create OSINT task & retrieve curated demonstration results
        r = client.post(
            "/api/osint/tasks",
            json={
                "investigation_id": inv_id,
                "query": "meridian-pay-billing.example",
                "source_keys": ["demo_curated", "demo_gov_registry"],
            },
            headers=headers,
        )
        r.raise_for_status()
        osint_data = r.json()
        finding = osint_data["findings"][0]
        print(f"[STEP 7-8] OSINT Task {osint_data['task']['task_code']} -> {len(osint_data['findings'])} synthetic findings")

        # 9. Link finding to evidence
        r = client.post(
            f"/api/osint/findings/{finding['id']}/link-evidence",
            json={"evidence_id": ev["id"], "link_rationale": "Correlates lookalike domain in log with RDAP record."},
            headers=headers,
        )
        r.raise_for_status()
        print(f"[STEP 9] Linked {finding['finding_code']} <-> {ev['evidence_code']}")

        # 10. Generate PDF investigation report
        r = client.post(
            "/api/reports",
            json={"investigation_id": inv_id, "format": "PDF", "include_unverified": True},
            headers=headers,
        )
        r.raise_for_status()
        rpt = r.json()
        print(f"[STEP 10] Generated PDF Report {rpt['report_code']} | SHA-256={rpt['sha256_hash'][:24]}...")

        # 11. Review complete unified timeline
        r = client.get(f"/api/investigations/{inv_id}/workspace", headers=headers)
        r.raise_for_status()
        ws = r.json()
        print(f"[STEP 11] Unified Workspace Timeline Events: {len(ws['timeline'])} across domains {sorted({t['domain'] for t in ws['timeline']})}")

    print("\nALL 11 LIVE DEMONSTRATION STEPS PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
