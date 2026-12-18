from tests.conftest import auth_headers


def test_empty_database_returns_zero_counts_and_no_fake_records(client):
    """Test A: Freshly initialized database contains zero fake investigations, evidence, or OSINT findings."""
    admin_hdrs = auth_headers(client, "admin", "AdminPass!2026")

    dash = client.get("/api/dashboard/overview", headers=admin_hdrs)
    assert dash.status_code == 200
    d = dash.json()
    assert d["total_investigations"] == 0
    assert d["total_evidence"] == 0
    assert d["total_osint_tasks"] == 0
    assert d["total_osint_findings"] == 0
    assert d["total_reports"] == 0
    assert d["recent_investigations"] == []

    # Provider status endpoint reports real configuration state
    prov = client.get("/api/osint/providers/status", headers=admin_hdrs)
    assert prov.status_code == 200
    providers = {p["source_key"]: p for p in prov.json()["providers"]}
    assert "demo_curated" not in providers
    assert providers["configured_serpapi"]["status"] == "Requires configuration"
    assert providers["live_public_web"]["status"] in {"Ready", "Disabled by policy"}
