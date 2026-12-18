from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.security import hash_password
from app.database import SessionLocal
from app.models.auth import Role, SystemSetting, User
from app.models.osint import OSINTSource


def initialize_operational_baseline(db: Session) -> None:
    """Idempotent initialization of Roles, initial operational accounts, System Settings, and Live OSINT Sources.

    Strictly does NOT create fake investigations, evidence, OSINT findings, reports, or notifications.
    """
    settings = get_settings()

    # 1. Roles
    role_defs = {
        "ADMIN": {
            "description": "Full platform administration, user management, settings, audit logs, and all investigations.",
            "permissions": {"admin": True, "write": True, "forensics": True, "osint": True, "reports": True},
        },
        "INVESTIGATOR": {
            "description": "Create and manage investigations, register evidence, run OSINT tasks, and generate reports.",
            "permissions": {"admin": False, "write": True, "forensics": True, "osint": True, "reports": True},
        },
        "ANALYST": {
            "description": "Conduct forensic examinations, verify integrity, review OSINT findings, and add analytical notes.",
            "permissions": {"admin": False, "write": True, "forensics": True, "osint": True, "reports": True},
        },
        "VIEWER": {
            "description": "Read-only access to explicitly assigned investigation records and reports.",
            "permissions": {"admin": False, "write": False, "forensics": False, "osint": False, "reports": False},
        },
    }
    roles: dict[str, Role] = {}
    for rname, meta in role_defs.items():
        role = db.scalar(select(Role).where(Role.name == rname))
        if not role:
            role = Role(name=rname, description=meta["description"], permissions_json=meta["permissions"])
            db.add(role)
            db.flush()
        roles[rname] = role

    # 2. Initial Operational Accounts (created only if username does not already exist)
    user_defs = [
        ("admin", "admin@toi.local", "Elena Vance", "AdminPass!2026", "ADMIN", "Platform Governance"),
        ("investigator", "investigator@toi.local", "Marcus Sterling", "Investigator!2026", "INVESTIGATOR", "Digital Investigations"),
        ("analyst", "analyst@toi.local", "Priya Nair", "Analyst!2026", "ANALYST", "Forensics & Intelligence"),
        ("viewer", "viewer@toi.local", "Jordan Ellis", "Viewer!2026", "VIEWER", "Compliance & Audit"),
    ]
    for uname, email, full_name, pwd, rname, dept in user_defs:
        user = db.scalar(select(User).where(User.username == uname))
        if not user:
            user = User(
                username=uname,
                email=email,
                full_name=full_name,
                password_hash=hash_password(pwd),
                role_id=roles[rname].id,
                department=dept,
                is_active=True,
                is_synthetic=False,
            )
            db.add(user)
            db.flush()

    # 3. System Settings
    setting_defs = [
        ("max_upload_mb", str(settings.MAX_EVIDENCE_UPLOAD_MB), "integer", "Maximum permitted evidence file upload size in MB.", False),
        ("allowed_extensions", settings.ALLOWED_EVIDENCE_EXTENSIONS, "string", "Comma-separated whitelist of permitted evidence extensions.", False),
        ("osint_allow_live_queries", "true" if settings.OSINT_ALLOW_LIVE_QUERIES else "false", "boolean", "Enable live outbound queries to permitted public OSINT providers.", False),
        ("viewer_can_download_raw_evidence", "false", "boolean", "Allow VIEWER role users to download raw evidence files.", False),
        ("demo_mode_banner", "false", "boolean", "Legacy setting (disabled in live-data mode).", False),
        ("serpapi_api_key", settings.SERPAPI_API_KEY, "secret", "Optional SerpAPI credential for external search provider.", True),
        ("bing_search_api_key", settings.BING_SEARCH_API_KEY, "secret", "Optional Bing Web Search credential.", True),
    ]
    for key, val, vtype, desc, is_sens in setting_defs:
        existing_set = db.scalar(select(SystemSetting).where(SystemSetting.setting_key == key))
        if not existing_set:
            db.add(
                SystemSetting(
                    setting_key=key,
                    setting_value=val,
                    value_type=vtype,
                    description=desc,
                    is_sensitive=is_sens,
                )
            )

    # 4. Live Public OSINT Sources (NO fake/demo providers)
    source_defs = [
        ("live_public_web", "Live Public Web Search (DuckDuckGo)", "LIVE_WEB_SEARCH", "Queries publicly indexed web results via DuckDuckGo.", "https://duckduckgo.com", False, True, True, True),
        ("live_rdap_domain", "Live Public RDAP Domain Registry (rdap.org)", "LIVE_RDAP", "Queries public IANA/RDAP domain registration records.", "https://rdap.org", False, True, True, True),
        ("live_wikipedia", "Wikipedia Public Knowledge API", "PUBLIC_REFERENCE", "Queries public Wikipedia encyclopedia articles via MediaWiki API.", "https://en.wikipedia.org", False, True, True, True),
        ("live_crtsh", "Public Certificate Transparency Logs (crt.sh)", "CERT_TRANSPARENCY", "Queries public TLS certificate logs on crt.sh for a domain.", "https://crt.sh", False, True, True, True),
        ("configured_serpapi", "External Search API (SerpAPI)", "LIVE_WEB_SEARCH", "Configurable SerpAPI search provider (requires SERPAPI_API_KEY).", "https://serpapi.com", True, bool(settings.SERPAPI_API_KEY), bool(settings.SERPAPI_API_KEY), True),
        ("configured_bing", "External Search API (Bing Web Search)", "LIVE_WEB_SEARCH", "Configurable Microsoft Bing search API (requires BING_SEARCH_API_KEY).", "https://api.bing.microsoft.com", True, bool(settings.BING_SEARCH_API_KEY), bool(settings.BING_SEARCH_API_KEY), True),
    ]
    for skey, name, stype, desc, url, req_key, is_conf, is_en, is_live in source_defs:
        src = db.scalar(select(OSINTSource).where(OSINTSource.source_key == skey))
        if not src:
            db.add(
                OSINTSource(
                    source_key=skey,
                    name=name,
                    source_type=stype,
                    description=desc,
                    base_url=url,
                    requires_api_key=req_key,
                    is_configured=is_conf,
                    is_enabled=is_en,
                    is_live_provider=is_live,
                )
            )

    db.commit()


# Backwards-compatible alias for startup/test imports
seed_database = initialize_operational_baseline


if __name__ == "__main__":
    db = SessionLocal()
    try:
        initialize_operational_baseline(db)
        print("TOI operational baseline initialized (zero synthetic investigations/evidence).")
    finally:
        db.close()
