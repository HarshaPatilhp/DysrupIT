import io
import json
from datetime import datetime, timedelta, timezone

from PIL import Image, ImageDraw
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.audit import notify_user, record_audit_log
from app.core.ids import generate_sequence_code
from app.core.security import hash_password
from app.core.storage import compute_sha256, get_storage_backend
from app.database import SessionLocal
from app.models.auth import Role, SystemSetting, User
from app.models.forensic import ChainOfCustodyEvent, Evidence, ForensicExamination, ForensicFinding
from app.models.investigation import Investigation, InvestigationAssignment, InvestigationNote
from app.models.osint import EvidenceOSINTLink, OSINTFinding, OSINTSource, OSINTTask
from app.models.report import Report
from app.services.custody_service import append_custody_event
from app.services.evidence_service import register_evidence_item
from app.services.forensic_extractor import extract_safe_metadata
from app.services.forensiclens_service import analyze_image_evidence
from app.services.intelligence_service import run_multimodal_correlation
from app.services.osint_providers import get_osint_provider
from app.services.report_generator import build_investigation_report_pdf


def _build_synthetic_invoice_pdf() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    c.setTitle("SYNTHETIC DEMONSTRATION INVOICE INV-4092")
    c.setAuthor("Synthetic Billing Generator (Demo)")
    c.setSubject("Synthetic Forensic Sample PDF")
    c.setFont("Helvetica-Bold", 14)
    c.drawString(72, 730, "SYNTHETIC DEMONSTRATION RECORD - DISPUTED INVOICE #INV-4092")
    c.setFont("Helvetica", 10)
    c.drawString(72, 700, "Vendor Name: Apex Logistics Clearing Ltd. (Fictional Entity)")
    c.drawString(72, 682, "Remittance Portal: https://meridian-pay-billing.example/remit/4092")
    c.drawString(72, 664, "Contact Email: billing-notice@meridian-pay-billing.example")
    c.drawString(72, 646, "Source Relay IP Observed: 203.0.113.45 | Timestamp: 2026-11-28T14:22:10Z")
    c.drawString(72, 616, "Notice: Harmless synthetic sample PDF created for TOI PoC metadata inspection.")
    c.showPage()
    c.save()
    return buf.getvalue()


def _build_synthetic_portal_png() -> bytes:
    img = Image.new("RGB", (640, 320), color=(15, 23, 42))
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, 620, 300], outline=(56, 189, 248), width=2)
    draw.text((40, 48), "SYNTHETIC DEMO CAPTURE - PORTAL LOGIN ARTIFACT", fill=(226, 232, 240))
    draw.text((40, 90), "Observed URL: https://meridian-pay-billing.example/auth", fill=(148, 163, 184))
    draw.text((40, 120), "Test Relay IP: 203.0.113.45 (RFC 5737 Documentation Range)", fill=(148, 163, 184))
    draw.text((40, 160), "Created exclusively as harmless synthetic image evidence.", fill=(250, 204, 21))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def seed_database(db: Session) -> None:
    """Idempotent seed for roles, synthetic demo accounts, OSINT sources, settings, and synthetic case."""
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

    # 2. Synthetic Users
    user_defs = [
        ("admin", "admin@toi-demo.example", "Elena Vance (Demo Admin)", "AdminPass!2026", "ADMIN", "Platform Governance"),
        ("investigator", "investigator@toi-demo.example", "Marcus Sterling (Demo Investigator)", "Investigator!2026", "INVESTIGATOR", "Cyber Investigations"),
        ("analyst", "analyst@toi-demo.example", "Priya Nair (Demo Analyst)", "Analyst!2026", "ANALYST", "Forensics & Intelligence"),
        ("viewer", "viewer@toi-demo.example", "Jordan Ellis (Demo Viewer)", "Viewer!2026", "VIEWER", "Compliance & Audit"),
    ]
    users: dict[str, User] = {}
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
                is_synthetic=True,
            )
            db.add(user)
            db.flush()
        users[uname] = user

    # 3. System Settings
    setting_defs = [
        ("max_upload_mb", str(settings.MAX_EVIDENCE_UPLOAD_MB), "integer", "Maximum permitted evidence file upload size in MB.", False),
        ("allowed_extensions", settings.ALLOWED_EVIDENCE_EXTENSIONS, "string", "Comma-separated whitelist of permitted evidence extensions.", False),
        ("osint_allow_live_queries", "true" if settings.OSINT_ALLOW_LIVE_QUERIES else "false", "boolean", "Enable live outbound queries to public OSINT APIs (DuckDuckGo / RDAP).", False),
        ("viewer_can_download_raw_evidence", "false", "boolean", "Allow VIEWER role users to download raw evidence files.", False),
        ("demo_mode_banner", "true", "boolean", "Display synthetic demonstration notice across seeded demonstration cases.", False),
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

    # 4. OSINT Sources
    source_defs = [
        ("demo_curated", "TOI Curated OSINT Demonstration Dataset", "DEMO_CURATED", "Deterministic synthetic OSINT dataset for domain, advisory, and vendor workflows.", "https://osint-demo.toi.example", False, True, True, False),
        ("demo_gov_registry", "Public Corporate & Registry Open Data (Demo)", "GOV_PORTAL", "Synthetic business filing and regulatory disclosure records.", "https://registry-demo.toi.example", False, True, True, False),
        ("demo_news_archive", "Public Security Advisories & News Feed (Demo)", "NEWS_FEED", "Synthetic CERT bulletins and public news press archives.", "https://advisory-demo.toi.example", False, True, True, False),
        ("live_public_web", "Live Public Web Search (DuckDuckGo)", "LIVE_WEB_SEARCH", "Queries publicly indexed web results via DDGS when live OSINT queries are enabled.", "https://duckduckgo.com", False, True, True, True),
        ("live_rdap_domain", "Live Public RDAP Domain Registry (rdap.org)", "LIVE_RDAP", "Queries public IANA/RDAP domain registration records when live OSINT queries are enabled.", "https://rdap.org", False, True, True, True),
        ("configured_serpapi", "External Search API (SerpAPI)", "LIVE_WEB_SEARCH", "Configurable third-party search API requiring SERPAPI_API_KEY.", "https://serpapi.com", True, bool(settings.SERPAPI_API_KEY), bool(settings.SERPAPI_API_KEY), True),
        ("configured_bing", "External Search API (Bing Web Search)", "LIVE_WEB_SEARCH", "Configurable Microsoft Bing search API requiring BING_SEARCH_API_KEY.", "https://api.bing.microsoft.com", True, bool(settings.BING_SEARCH_API_KEY), bool(settings.BING_SEARCH_API_KEY), True),
    ]
    sources_map: dict[str, OSINTSource] = {}
    for skey, name, stype, desc, url, req_key, is_conf, is_en, is_live in source_defs:
        src = db.scalar(select(OSINTSource).where(OSINTSource.source_key == skey))
        if not src:
            src = OSINTSource(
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
            db.add(src)
            db.flush()
        sources_map[skey] = src

    # Check if synthetic demonstration investigation already exists
    if db.scalar(select(Investigation).where(Investigation.investigation_code == "TOI-2026-0001")):
        db.commit()
        return

    now = datetime.now(timezone.utc)
    investigator = users["investigator"]
    analyst = users["analyst"]
    viewer = users["viewer"]
    admin = users["admin"]

    # 5. Primary Synthetic Demonstration Investigation
    inv1 = Investigation(
        investigation_code="TOI-2026-0001",
        title="[SYNTHETIC DEMO] Vendor Invoice Portal Spoofing & Remittance Tampering Review",
        description=(
            "Synthetic demonstration investigation examining an alleged lookalike billing portal "
            "(meridian-pay-billing.example), altered PDF remittance instructions, and gateway access logs. "
            "All entities, domains, IP addresses (RFC 5737 test ranges), and files are fictional."
        ),
        category="Cyber & Fraud Incident",
        priority="HIGH",
        status="Active",
        progress_percent=65,
        summary=(
            "Initial intake correlates gateway HTTP logs (203.0.113.45) and disputed invoice PDF metadata "
            "with synthetic open-source RDAP registration records indicating domain creation 14 days prior."
        ),
        conclusion=(
            "Preliminary correlation remains under formal analyst verification. "
            "Verified forensic hashes confirm log integrity; OSINT domain ownership findings await secondary sign-off."
        ),
        created_by_id=investigator.id,
        lead_investigator_id=investigator.id,
        is_synthetic=True,
        created_at=now - timedelta(days=3),
    )
    db.add(inv1)
    db.flush()

    for u, arole in [
        (investigator, "Lead Investigator"),
        (analyst, "Forensic & OSINT Analyst"),
        (viewer, "Compliance Auditor (Read-Only)"),
    ]:
        db.add(
            InvestigationAssignment(
                investigation_id=inv1.id,
                user_id=u.id,
                assignment_role=arole,
                assigned_by_id=admin.id,
            )
        )

    # Register synthetic harmless evidence files through the real forensic storage/hash pipeline
    log_bytes = (
        "2026-11-28T14:20:02Z GET https://meridian-pay-billing.example/remit/4092 src=203.0.113.45 status=200\n"
        "2026-11-28T14:21:44Z POST https://meridian-pay-billing.example/api/invoice src=203.0.113.45 user=billing-notice@meridian-pay-billing.example\n"
        "2026-11-28T14:22:10Z DOWNLOAD invoice_inv4092_remit.pdf src=198.51.100.19 bytes=48210\n"
    ).encode("utf-8")

    alert_json = json.dumps(
        {
            "synthetic_demo": True,
            "alert_id": "ALRT-DEMO-9081",
            "timestamp": "2026-11-28T14:23:00Z",
            "observed_domain": "meridian-pay-billing.example",
            "relay_ip": "203.0.113.45",
            "reported_by": "finance-ops@meridian-pay.example",
            "severity": "HIGH",
        },
        indent=2,
    ).encode("utf-8")

    pdf_bytes = _build_synthetic_invoice_pdf()
    png_bytes = _build_synthetic_portal_png()

    ev1 = register_evidence_item(
        db,
        investigation=inv1,
        submitted_by=investigator,
        filename="synthetic_gateway_access.txt",
        content=log_bytes,
        declared_mime="text/plain",
        category="Log / Text",
        description="Synthetic edge proxy access log excerpt showing requests involving meridian-pay-billing.example.",
        source_info="Synthetic Edge Gateway Archive (Demo Fixture)",
        collection_date=now - timedelta(days=2, hours=5),
        remarks="Harmless synthetic log fixture.",
        is_synthetic=True,
    )
    ev2 = register_evidence_item(
        db,
        investigation=inv1,
        submitted_by=investigator,
        filename="synthetic_disputed_invoice_4092.pdf",
        content=pdf_bytes,
        declared_mime="application/pdf",
        category="Document",
        description="Synthetic disputed vendor PDF invoice containing lookalike remittance domain reference.",
        source_info="Finance Accounts Payable Mailbox (Synthetic Demo)",
        collection_date=now - timedelta(days=2, hours=3),
        remarks="Original bytes preserved for PDF metadata examination.",
        is_synthetic=True,
    )
    ev3 = register_evidence_item(
        db,
        investigation=inv1,
        submitted_by=investigator,
        filename="synthetic_siem_alert_bundle.json",
        content=alert_json,
        declared_mime="application/json",
        category="Structured Data",
        description="Synthetic SIEM triage alert JSON referencing RFC 5737 test IP 203.0.113.45.",
        source_info="Synthetic SIEM Export",
        collection_date=now - timedelta(days=2),
        remarks="Structured JSON payload.",
        is_synthetic=True,
    )
    ev4 = register_evidence_item(
        db,
        investigation=inv1,
        submitted_by=analyst,
        filename="synthetic_portal_capture.png",
        content=png_bytes,
        declared_mime="image/png",
        category="Image",
        description="Synthetic screenshot artifact depicting lookalike vendor login banner.",
        source_info="Analyst Sandbox Browser Capture (Synthetic)",
        collection_date=now - timedelta(days=1, hours=10),
        remarks="PNG dimensions and metadata inspected safely.",
        is_synthetic=True,
    )

    # Forensic examination on ev1 and ev2
    storage = get_storage_backend()
    meta1, ind1 = extract_safe_metadata(
        filename=ev1.original_filename,
        extension=ev1.file_extension,
        mime_type=ev1.mime_type,
        content=storage.read_original(ev1.storage_key),
        sha256_hash=ev1.sha256_hash,
    )
    exam1 = ForensicExamination(
        exam_code=generate_sequence_code(db, ForensicExamination, ForensicExamination.exam_code, "EXM"),
        evidence_id=ev1.id,
        investigation_id=inv1.id,
        examiner_id=analyst.id,
        status="Completed",
        integrity_verified=True,
        extracted_metadata=meta1,
        automated_indicators=ind1,
        examiner_observations=(
            "Manual analyst review confirms three log lines reference RFC 5737 documentation test IP "
            "203.0.113.45 and lookalike domain meridian-pay-billing.example within a 2-minute window."
        ),
        methodology="SHA-256 baseline check followed by static UTF-8 line and indicator parsing.",
        summary="Gateway log integrity verified; extracted lookalike domain and test relay indicators.",
        started_at=now - timedelta(days=1, hours=6),
        completed_at=now - timedelta(days=1, hours=5),
    )
    db.add(exam1)
    db.flush()
    ev1.examination_status = "Verified"
    append_custody_event(
        db,
        evidence=ev1,
        event_type="EXAMINED",
        actor=analyst,
        notes=f"Completed forensic examination {exam1.exam_code}.",
    )

    db.add(
        ForensicFinding(
            finding_code=generate_sequence_code(db, ForensicFinding, ForensicFinding.finding_code, "FFN"),
            examination_id=exam1.id,
            evidence_id=ev1.id,
            investigation_id=inv1.id,
            title="Automated Indicator Match: 203.0.113.45 & Lookalike Domain",
            category="Network Indicator",
            severity="HIGH",
            origin_kind="AUTOMATED_EXTRACTION",
            verification_status="Verified",
            description="Static regex extraction identified IPv4 203.0.113.45 and URL meridian-pay-billing.example inside synthetic gateway logs.",
            details_json={"ipv4": ["203.0.113.45"], "domain": "meridian-pay-billing.example"},
            created_by_id=analyst.id,
        )
    )
    db.add(
        ForensicFinding(
            finding_code=generate_sequence_code(db, ForensicFinding, ForensicFinding.finding_code, "FFN"),
            examination_id=exam1.id,
            evidence_id=ev1.id,
            investigation_id=inv1.id,
            title="Analyst Observation: Sequential Invoice Download Pattern",
            category="Behavioral Sequence",
            severity="MEDIUM",
            origin_kind="INVESTIGATOR_OBSERVATION",
            verification_status="Verified",
            description="Analyst verified sequence between POST remittance update and PDF retrieval from 198.51.100.19.",
            details_json={"analyst_reviewed": True},
            created_by_id=analyst.id,
        )
    )

    # OSINT Research Task & Findings linked to ev1
    task1 = OSINTTask(
        task_code=generate_sequence_code(db, OSINTTask, OSINTTask.task_code, "OSINT-TASK"),
        investigation_id=inv1.id,
        query="meridian-pay-billing.example 203.0.113.45 Apex Logistics",
        selected_sources=["demo_curated", "demo_gov_registry", "demo_news_archive"],
        status="Completed",
        execution_mode="DEMONSTRATION",
        result_count=3,
        notes="Seeded synthetic OSINT discovery task correlating domain and vendor registry data.",
        created_by_id=investigator.id,
        created_at=now - timedelta(days=1, hours=4),
        completed_at=now - timedelta(days=1, hours=4),
    )
    db.add(task1)
    db.flush()

    created_osint: list[OSINTFinding] = []
    for idx, skey in enumerate(["demo_curated", "demo_gov_registry", "demo_news_archive"]):
        provider = get_osint_provider(skey)
        if not provider:
            continue
        items, _ = provider.search(task1.query)
        for item in items[:1]:
            fnd = OSINTFinding(
                finding_code=generate_sequence_code(db, OSINTFinding, OSINTFinding.finding_code, "OSINT-FND"),
                investigation_id=inv1.id,
                task_id=task1.id,
                source_id=sources_map[skey].id,
                source_name=item.source_name,
                source_url=item.source_url,
                query_used=task1.query,
                origin_type=item.origin_type,
                is_synthetic=True,
                title=item.title,
                retrieved_info=item.retrieved_info,
                category=item.category,
                collection_timestamp=now - timedelta(days=1, hours=3 - idx),
                publication_timestamp=item.publication_timestamp,
                relevance_status="Relevant" if idx < 2 else "Unreviewed",
                verification_status="Verified" if idx == 0 else "Pending Verification",
                relevance_notes="Matches lookalike billing domain observed in EVD-2026-0001." if idx == 0 else "",
                investigator_remarks="Synthetic demonstration intelligence record." if idx == 0 else "Awaiting secondary analyst verification.",
                raw_payload_json=item.raw_payload,
                created_by_id=investigator.id,
                reviewed_by_id=analyst.id if idx == 0 else None,
            )
            db.add(fnd)
            db.flush()
            created_osint.append(fnd)

    if created_osint:
        db.add(
            EvidenceOSINTLink(
                investigation_id=inv1.id,
                evidence_id=ev1.id,
                osint_finding_id=created_osint[0].id,
                link_rationale="Gateway log domain 'meridian-pay-billing.example' and test IP 203.0.113.45 match synthetic RDAP finding.",
                linked_by_id=analyst.id,
            )
        )
        append_custody_event(
            db,
            evidence=ev1,
            event_type="LINKED_TO_FINDING",
            actor=analyst,
            notes=f"Cross-linked to {created_osint[0].finding_code}.",
        )

    # Notes
    db.add(
        InvestigationNote(
            investigation_id=inv1.id,
            author_id=analyst.id,
            note_type="VERIFICATION",
            content="Verified SHA-256 baseline hashes for EVD-2026-0001 through EVD-2026-0004. All synthetic evidence files remain unaltered.",
            is_verified_fact=True,
        )
    )
    db.add(
        InvestigationNote(
            investigation_id=inv1.id,
            author_id=investigator.id,
            note_type="ANALYTICAL",
            content="Pending verification of statutory registry amendment (Apex Logistics Clearing Ltd.) before closing case.",
            is_verified_fact=False,
        )
    )

    # Seeded Report for inv1
    rpt_code = generate_sequence_code(db, Report, Report.report_code, "RPT")
    pdf_report = build_investigation_report_pdf(
        report_code=rpt_code,
        title=f"{inv1.investigation_code} Interim Investigation Briefing",
        investigation=inv1,
        assignments=list(db.scalars(select(InvestigationAssignment).where(InvestigationAssignment.investigation_id == inv1.id)).all()),
        evidence_items=[ev1, ev2, ev3, ev4],
        examinations=[exam1],
        forensic_findings=list(db.scalars(select(ForensicFinding).where(ForensicFinding.investigation_id == inv1.id)).all()),
        custody_events=list(db.scalars(select(ChainOfCustodyEvent).where(ChainOfCustodyEvent.investigation_id == inv1.id)).all()),
        osint_findings=created_osint,
        notes=list(db.scalars(select(InvestigationNote).where(InvestigationNote.investigation_id == inv1.id)).all()),
        generated_by_name=investigator.full_name,
        include_unverified=True,
    )
    rpt_sha = compute_sha256(pdf_report)
    rpt_key = storage.save_derived("reports", f"{rpt_code}.pdf", pdf_report)
    db.add(
        Report(
            report_code=rpt_code,
            investigation_id=inv1.id,
            title=f"{inv1.investigation_code} Interim Investigation Briefing",
            format="PDF",
            storage_key=rpt_key,
            sha256_hash=rpt_sha,
            include_unverified=True,
            summary_snapshot={"evidence_count": 4, "osint_findings_count": len(created_osint)},
            generated_by_id=investigator.id,
        )
    )

    # 6. Second Synthetic Investigation (restricted from VIEWER for RBAC demonstration)
    inv2 = Investigation(
        investigation_code="TOI-2026-0002",
        title="[SYNTHETIC DEMO] Supply-Chain Mirror Telemetry & Certificate Audit",
        description=(
            "Restricted synthetic case evaluating an anomalous certificate transparency log observation "
            "for mirror.veritas-pkg.example and correlating package checksum manifests."
        ),
        category="Infrastructure & Integrity",
        priority="CRITICAL",
        status="Escalated",
        progress_percent=40,
        summary="Escalated for senior forensic analyst review; pending evidence hash cross-check.",
        created_by_id=admin.id,
        lead_investigator_id=investigator.id,
        is_synthetic=True,
        created_at=now - timedelta(days=1),
    )
    db.add(inv2)
    db.flush()
    for u, arole in [(investigator, "Lead Investigator"), (analyst, "Forensic Analyst")]:
        db.add(
            InvestigationAssignment(
                investigation_id=inv2.id,
                user_id=u.id,
                assignment_role=arole,
                assigned_by_id=admin.id,
            )
        )

    csv_bytes = (
        "package_name,version,expected_sha256,mirror_host,observed_timestamp\n"
        "veritas-core,2.4.1,9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08,mirror.veritas-pkg.example,2026-11-21T07:35:00Z\n"
        "veritas-cli,1.9.0,4b227777d4dd1fc61c6f884f48641d02b4d121d3fd328cb08b5531fcacdabf8a,cdn.veritas-pkg.example,2026-11-21T07:36:12Z\n"
    ).encode("utf-8")
    register_evidence_item(
        db,
        investigation=inv2,
        submitted_by=analyst,
        filename="synthetic_release_manifest.csv",
        content=csv_bytes,
        declared_mime="text/csv",
        category="Structured Data",
        description="Synthetic package release checksum ledger for mirror telemetry review.",
        source_info="Synthetic Build Ledger (Demo)",
        collection_date=now - timedelta(hours=18),
        remarks="Pending full forensic examination.",
        is_synthetic=True,
    )

    notify_user(
        db,
        user_id=investigator.id,
        title="Escalated Case Assigned: TOI-2026-0002",
        message="You are assigned as Lead Investigator on Supply-Chain Mirror Telemetry & Certificate Audit.",
        severity="critical",
        link_path=f"/investigations/{inv2.id}",
    )
    notify_user(
        db,
        user_id=analyst.id,
        title="Pending Verification: OSINT & CSV Evidence",
        message="1 synthetic evidence file pending examination in TOI-2026-0002 and OSINT findings await verification in TOI-2026-0001.",
        severity="warning",
        link_path="/forensics/evidence",
    )

    record_audit_log(
        db,
        action="SYSTEM_DEMO_SEEDED",
        resource_type="system",
        resource_id="TOI-POC",
        actor=admin,
        details={"investigations_seeded": ["TOI-2026-0001", "TOI-2026-0002"]},
    )
    # Run initial ForensicLens ELA on synthetic PNG and TOI Intelligence correlation on inv1
    analyze_image_evidence(db, evidence=ev4, actor=analyst)
    run_multimodal_correlation(db, investigation_id=inv1.id)
    db.commit()


if __name__ == "__main__":
    db = SessionLocal()
    try:
        seed_database(db)
        print("TOI database seeded successfully with synthetic demonstration dataset.")
    finally:
        db.close()
