from tests.conftest import auth_headers


def test_investigation_lifecycle_notes_and_assignments(client):
    inv_hdrs = auth_headers(client, "investigator", "Investigator!2026")
    analyst_hdrs = auth_headers(client, "analyst", "Analyst!2026")

    # Create investigation
    created = client.post(
        "/api/investigations",
        json={
            "title": "Synthetic Unit Test Case",
            "description": "Verifying creation, status updates, assignments, and notes.",
            "category": "Cyber & Digital Incident",
            "priority": "HIGH",
            "status": "New",
            "is_synthetic": True,
        },
        headers=inv_hdrs,
    )
    assert created.status_code == 201
    case = created.json()
    assert case["investigation_code"].startswith("TOI-")
    case_id = case["id"]

    # Update status across allowed statuses
    for st in ("Active", "Under Review", "Pending Verification", "Escalated"):
        upd = client.patch(f"/api/investigations/{case_id}", json={"status": st}, headers=inv_hdrs)
        assert upd.status_code == 200
        assert upd.json()["status"] == st

    # Assign analyst
    directory = client.get("/api/users/directory", headers=inv_hdrs).json()
    analyst_user = next(u for u in directory if u["username"] == "analyst")
    assign = client.post(
        f"/api/investigations/{case_id}/assignments",
        json={"user_id": analyst_user["id"], "assignment_role": "Forensic Reviewer"},
        headers=inv_hdrs,
    )
    assert assign.status_code == 201

    # Analyst cannot alter title
    forbidden_upd = client.patch(
        f"/api/investigations/{case_id}",
        json={"title": "Analyst Hijack"},
        headers=analyst_hdrs,
    )
    assert forbidden_upd.status_code == 403

    # Analyst can add verified note
    note = client.post(
        f"/api/investigations/{case_id}/notes",
        json={"note_type": "VERIFICATION", "content": "Confirmed test artifact checksums.", "is_verified_fact": True},
        headers=analyst_hdrs,
    )
    assert note.status_code == 201
    assert note.json()["is_verified_fact"] is True

    # Unified timeline returns events
    tl = client.get(f"/api/investigations/{case_id}/timeline", headers=inv_hdrs)
    assert tl.status_code == 200
    assert len(tl.json()) >= 2
