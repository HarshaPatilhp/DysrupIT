from tests.conftest import auth_headers


def test_osint_task_live_disabled_warning_and_linking(client):
    inv_hdrs = auth_headers(client, "investigator", "Investigator!2026")
    analyst_hdrs = auth_headers(client, "analyst", "Analyst!2026")

    case = client.post(
        "/api/investigations",
        json={"title": "OSINT Integration Case", "description": "Verify provider errors, manual findings, and linking"},
        headers=inv_hdrs,
    ).json()
    case_id = case["id"]
    case2 = client.post(
        "/api/investigations",
        json={"title": "Second OSINT Case", "description": "Verify cross-case link guard"},
        headers=inv_hdrs,
    ).json()

    directory = client.get("/api/users/directory", headers=inv_hdrs).json()
    analyst_id = next(u["id"] for u in directory if u["username"] == "analyst")
    for cid in (case_id, case2["id"]):
        client.post(
            f"/api/investigations/{cid}/assignments",
            json={"user_id": analyst_id, "assignment_role": "Analyst"},
            headers=inv_hdrs,
        )

    # Running live_public_web while OSINT_ALLOW_LIVE_QUERIES=false must warn and NOT fabricate results
    run = client.post(
        "/api/osint/tasks",
        json={
            "investigation_id": case_id,
            "query": "example.org",
            "source_keys": ["live_public_web"],
        },
        headers=inv_hdrs,
    )
    assert run.status_code == 201
    data = run.json()
    assert len(data["findings"]) == 0
    assert any("disabled" in w.lower() for w in data["warnings"])

    # Record a genuine manual finding with source URL
    manual = client.post(
        "/api/osint/findings/manual",
        json={
            "investigation_id": case_id,
            "source_name": "Public Registry Notice",
            "source_url": "https://example.org/registry/123",
            "title": "Public Filing Entry",
            "retrieved_info": "Manually recorded open-source registry notice.",
        },
        headers=inv_hdrs,
    )
    assert manual.status_code == 201
    finding_id = manual.json()["id"]

    # Review & verify finding
    upd = client.patch(
        f"/api/osint/findings/{finding_id}",
        json={
            "relevance_status": "Relevant",
            "verification_status": "Verified",
            "relevance_notes": "Matches uploaded evidence.",
        },
        headers=analyst_hdrs,
    )
    assert upd.status_code == 200
    assert upd.json()["verification_status"] == "Verified"

    # Link to evidence in same case
    ev1 = client.post(
        "/api/evidence",
        data={"investigation_id": str(case_id), "category": "Log / Text", "description": "Log 1", "source_info": "Test"},
        files={"file": ("osint_log1.txt", b"Log line referencing example.org", "text/plain")},
        headers=inv_hdrs,
    ).json()
    lnk = client.post(
        f"/api/osint/findings/{finding_id}/link-evidence",
        json={"evidence_id": ev1["id"], "link_rationale": "Indicator match across log and OSINT."},
        headers=analyst_hdrs,
    )
    assert lnk.status_code == 200
    assert any(x["evidence_id"] == ev1["id"] for x in lnk.json()["linked_evidence"])

    # Cross-investigation linking must be rejected
    ev2 = client.post(
        "/api/evidence",
        data={"investigation_id": str(case2["id"]), "category": "Log / Text", "description": "Log 2", "source_info": "Test"},
        files={"file": ("osint_log2.txt", b"Other case log", "text/plain")},
        headers=inv_hdrs,
    ).json()
    bad_lnk = client.post(
        f"/api/osint/findings/{finding_id}/link-evidence",
        json={"evidence_id": ev2["id"], "link_rationale": "Cross case attempt"},
        headers=analyst_hdrs,
    )
    assert bad_lnk.status_code == 400

    # Export findings CSV & JSON
    csv_exp = client.get(f"/api/osint/findings/export?investigation_id={case_id}&format=csv", headers=inv_hdrs)
    assert csv_exp.status_code == 200
    assert "FindingCode" in csv_exp.text
    json_exp = client.get(f"/api/osint/findings/export?investigation_id={case_id}&format=json", headers=inv_hdrs)
    assert json_exp.status_code == 200
    assert isinstance(json_exp.json(), list)
