"""Safe, reversible cleanup script to remove seeded synthetic demo records while preserving genuine data."""
import os
import sqlite3
from datetime import datetime, timezone


def cleanup_database(db_path: str) -> None:
    abs_db = os.path.abspath(db_path)
    if not os.path.exists(abs_db):
        raise FileNotFoundError(f"Database not found: {abs_db}")

    backup_dir = os.path.join(os.path.dirname(abs_db), "backups")
    os.makedirs(backup_dir, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_path = os.path.join(backup_dir, f"toi_before_cleanup_{ts}.db")

    src = sqlite3.connect(abs_db)
    dst = sqlite3.connect(backup_path)
    src.backup(dst)
    dst.close()
    src.close()
    print(f"[BACKUP] Created consistent WAL backup at: {backup_path}")

    conn = sqlite3.connect(abs_db)
    conn.execute("PRAGMA foreign_keys=ON")
    cur = conn.cursor()

    # Identify ONLY confidently known seeded synthetic investigations
    demo_codes = ("TOI-2026-0001", "TOI-2026-0002")
    demo_rows = cur.execute(
        "SELECT id, investigation_code, title FROM investigations WHERE investigation_code IN (?, ?)",
        demo_codes,
    ).fetchall()
    demo_ids = [r[0] for r in demo_rows]

    for row in demo_rows:
        print(f"[CLEANUP] Removing seeded demo investigation: {row[1]} - {row[2]}")
        cur.execute("DELETE FROM investigations WHERE id = ?", (row[0],))

    # Remove demo-only OSINT sources
    demo_sources = ("demo_curated", "demo_gov_registry", "demo_news_archive")
    cur.execute(
        "DELETE FROM osint_sources WHERE source_key IN (?, ?, ?)",
        demo_sources,
    )

    # Remove seeded demo notifications & SYSTEM_DEMO_SEEDED audit entry
    if demo_ids:
        cur.execute("DELETE FROM notifications WHERE link_path LIKE '/investigations/1%' OR link_path LIKE '/investigations/2%' OR link_path = '/forensics/evidence'")
    cur.execute("DELETE FROM audit_logs WHERE action = 'SYSTEM_DEMO_SEEDED'")

    # Convert local operational accounts from is_synthetic=1 to operational local accounts (is_synthetic=0)
    cur.execute("UPDATE users SET is_synthetic = 0 WHERE username IN ('admin', 'investigator', 'analyst', 'viewer')")

    # Enable live OSINT queries and disable demo banner in system_settings
    cur.execute("UPDATE system_settings SET setting_value = 'true' WHERE setting_key = 'osint_allow_live_queries'")
    cur.execute("UPDATE system_settings SET setting_value = 'false' WHERE setting_key = 'demo_mode_banner'")

    # Log the cleanup action in audit_logs
    cur.execute(
        """
        INSERT INTO audit_logs (actor_id, actor_username, actor_role, action, resource_type, resource_id, status, details_json, created_at)
        VALUES (NULL, 'system', 'SYSTEM', 'DEMO_DATA_CLEANUP', 'database', 'toi.db', 'SUCCESS', ?, ?)
        """,
        (
            f'{{"removed_demo_investigations": {list(demo_codes)}, "preserved_investigations": ["TOI-2026-0003"], "backup": "{os.path.basename(backup_path)}"}}',
            datetime.now(timezone.utc).isoformat(),
        ),
    )

    conn.commit()

    remaining_invs = cur.execute("SELECT id, investigation_code, title FROM investigations").fetchall()
    print("[PRESERVED] Remaining investigations:", remaining_invs)
    print("[PRESERVED] Remaining evidence count:", cur.execute("SELECT COUNT(*) FROM evidence").fetchone()[0])
    print("[PRESERVED] Remaining OSINT findings count:", cur.execute("SELECT COUNT(*) FROM osint_findings").fetchone()[0])
    conn.close()


if __name__ == "__main__":
    cleanup_database("backend/data/toi.db")
