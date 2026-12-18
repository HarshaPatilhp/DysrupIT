from tests.conftest import auth_headers


def test_osint_task_live_disabled_warning_and_linking(client):
    inv_hdrs = auth_headers(client, "investigator", "Investigator!2026")
    analyst_hdrs = auth_headers(client, "analyst", "Analyst!2026")

    invs = client.get("/api/investigations", headers=inv_hdrs).json()
    case = next(i for i in invs if i["investigation_code"] == "TOI-2026-0001")

    # Select both demo_curated and live_public_web while live is disabled
    run = client.post(
        "/api/osint/tasks",
        json={
            "investigation_id": case["id"],
            "query": "meridian-pay-billing.example",
            "source_keys": ["demo_curated", "live_public_web"],
        },
        headers=inv_hdrs,
    )
    assert run.status_code == 201
    data = run.json()
    assert len(data["findings"]) >= 1
    assert all(f["origin_type"] == "DEMONSTRATION" for f in data["findings"])
    assert any("disabled" in w.lower() for w in data["warnings"])

    finding_id = data["findings"][0]["id"]

    # Review & verify finding
    upd = client.patch(
        f"/api/osint/findings/{finding_id}",
        json={
            "relevance_status": "Relevant",
            "verification_status": "Verified",
            "relevance_notes": "Matches synthetic log artifact.",
        },
        headers=analyst_hdrs,
    )
    assert upd.status_code == 200
    assert upd.json()["verification_status"] == "Verified"

    # Link to evidence in same case
    evs = client.get(f"/api/evidence?investigation_id={case['id']}", headers=analyst_hdrs).json()
    target_ev = evs[0]
    lnk = client.post(
        f"/api/osint/findings/{finding_id}/link-evidence",
        json={"evidence_id": target_ev["id"], "link_rationale": "Indicator match across log and OSINT."},
        headers=analyst_hdrs,
    )
    assert lnk.status_code == 200
    assert any(x["evidence_id"] == target_ev["id"] for x in lnk.json()["linked_evidence"])

    # Cross-investigation linking must be rejected
    case2 = next(i for i in invs if i["investigation_code"] == "TOI-2026-0002")
    evs_case2 = client.get(f"/api/evidence?investigation_id={case2['id']}", headers=analyst_hdrs).json()
    if evs_case2:
        bad_lnk = client.post(
            f"/api/osint/findings/{finding_id}/link-evidence",
            json={"evidence_id": evs_case2[0]["id"], "link_rationale": "Cross case attempt"},
            headers=analyst_hdrs,
        )
        assert bad_lnk.status_code == 400

    # Export findings CSV & JSON
    csv_exp = client.get(f"/api/osint/findings/export?investigation_id={case['id']}&format=csv", headers=inv_hdrs)
    assert csv_exp.status_code == 200
    assert "FindingCode" in csv_exp.text
    json_exp = client.get(f"/api/osint/findings/export?investigation_id={case['id']}&format=json", headers=inv_hdrs)
    assert json_exp.status_code == 200
    assert isinstance(json_exp.json(), list)
