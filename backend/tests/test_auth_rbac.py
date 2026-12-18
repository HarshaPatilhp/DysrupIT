from tests.conftest import auth_headers


def test_login_logout_and_session_revocation(client):
    # Invalid password returns 401
    bad = client.post("/api/auth/login", json={"username": "investigator", "password": "wrong-password"})
    assert bad.status_code == 401

    # Valid login returns token and user info
    login_resp = client.post("/api/auth/login", json={"username": "investigator", "password": "Investigator!2026"})
    assert login_resp.status_code == 200
    body = login_resp.json()
    assert body["user"]["username"] == "investigator"
    assert body["user"]["role_name"] == "INVESTIGATOR"
    headers = {"Authorization": f"Bearer {body['access_token']}"}

    # Authenticated /me works
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["username"] == "investigator"

    # Logout revokes session token
    out = client.post("/api/auth/logout", headers=headers)
    assert out.status_code == 200

    me_after = client.get("/api/auth/me", headers=headers)
    assert me_after.status_code == 401


def test_rbac_enforcement_across_roles(client):
    admin_hdrs = auth_headers(client, "admin", "AdminPass!2026")
    inv_hdrs = auth_headers(client, "investigator", "Investigator!2026")
    analyst_hdrs = auth_headers(client, "analyst", "Analyst!2026")
    viewer_hdrs = auth_headers(client, "viewer", "Viewer!2026")

    # Admin-only routes blocked for non-admins
    assert client.get("/api/users", headers=admin_hdrs).status_code == 200
    assert client.get("/api/users", headers=inv_hdrs).status_code == 403
    assert client.get("/api/settings", headers=analyst_hdrs).status_code == 403
    assert client.get("/api/settings", headers=viewer_hdrs).status_code == 403

    # Viewer cannot access audit logs
    assert client.get("/api/audit-logs", headers=viewer_hdrs).status_code == 403
    assert client.get("/api/audit-logs", headers=admin_hdrs).status_code == 200

    # Create two investigations: assign viewer ONLY to case1, NOT case2
    case1 = client.post(
        "/api/investigations",
        json={"title": "RBAC Assigned Case", "description": "Viewer assigned here"},
        headers=inv_hdrs,
    ).json()
    case2 = client.post(
        "/api/investigations",
        json={"title": "RBAC Restricted Case", "description": "Viewer NOT assigned here"},
        headers=admin_hdrs,
    ).json()
    directory = client.get("/api/users/directory", headers=admin_hdrs).json()
    viewer_id = next(u["id"] for u in directory if u["username"] == "viewer")
    client.post(
        f"/api/investigations/{case1['id']}/assignments",
        json={"user_id": viewer_id, "assignment_role": "Compliance Auditor"},
        headers=inv_hdrs,
    )
    client.post(
        "/api/evidence",
        data={"investigation_id": str(case1["id"]), "category": "Log / Text", "description": "RBAC test file", "source_info": "Test"},
        files={"file": ("rbac_test.txt", b"RBAC sample log line", "text/plain")},
        headers=inv_hdrs,
    )

    # Viewer can see case1 (assigned) but NOT case2 (unassigned)
    viewer_invs = client.get("/api/investigations", headers=viewer_hdrs)
    assert viewer_invs.status_code == 200
    codes = {i["investigation_code"] for i in viewer_invs.json()}
    assert case1["investigation_code"] in codes
    assert case2["investigation_code"] not in codes

    # Viewer cannot create investigation or write notes or download raw evidence
    create_denied = client.post(
        "/api/investigations",
        json={"title": "Unauthorized", "description": "Should fail"},
        headers=viewer_hdrs,
    )
    assert create_denied.status_code == 403

    # Restricted investigation direct fetch returns 403 for viewer
    assert client.get(f"/api/investigations/{case2['id']}", headers=viewer_hdrs).status_code == 403

    # Viewer raw evidence download blocked by policy
    ev_list = client.get("/api/evidence", headers=viewer_hdrs).json()
    assert len(ev_list) > 0
    assert client.get(f"/api/evidence/{ev_list[0]['id']}/download", headers=viewer_hdrs).status_code == 403


def test_admin_user_lifecycle_and_settings_update(client):
    admin_hdrs = auth_headers(client, "admin", "AdminPass!2026")

    # Create temporary investigator
    created = client.post(
        "/api/users",
        json={
            "username": "temp_analyst",
            "email": "temp_analyst@toi-demo.example",
            "full_name": "Temp Test Analyst",
            "password": "TempUser!2026",
            "role_name": "ANALYST",
            "department": "QA Testing",
        },
        headers=admin_hdrs,
    )
    assert created.status_code == 201
    uid = created.json()["id"]

    # Login works
    ok = client.post("/api/auth/login", json={"username": "temp_analyst", "password": "TempUser!2026"})
    assert ok.status_code == 200

    # Deactivate user -> login returns 403
    deact = client.patch(f"/api/users/{uid}", json={"is_active": False}, headers=admin_hdrs)
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False

    blocked = client.post("/api/auth/login", json={"username": "temp_analyst", "password": "TempUser!2026"})
    assert blocked.status_code == 403

    # System settings update
    upd_set = client.patch(
        "/api/settings/max_upload_mb",
        json={"setting_value": "30"},
        headers=admin_hdrs,
    )
    assert upd_set.status_code == 200
    assert upd_set.json()["setting_value"] == "30"
    # Restore default
    client.patch("/api/settings/max_upload_mb", json={"setting_value": "25"}, headers=admin_hdrs)
