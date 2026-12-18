import hashlib
import re
from datetime import datetime, timezone
from difflib import SequenceMatcher
from typing import Optional
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.ids import generate_sequence_code
from app.core.storage import StorageBackend, compute_sha256, get_storage_backend
from app.models.auth import User
from app.models.intelligence import SourceSnapshot
from app.models.investigation import Investigation


def _validate_public_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL must be a valid http:// or https:// public URL.")
    host = parsed.hostname or ""
    if host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"} or host.startswith("192.168.") or host.startswith("10."):
        raise ValueError("Private or loopback network addresses are blocked for OSINT URL collection.")
    return url.strip()


def _text_fingerprint(text: str) -> str:
    norm = re.sub(r"\s+", " ", text).strip().lower()
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def collect_source_snapshot(
    db: Session,
    *,
    investigation: Investigation,
    actor: User,
    source_url: str,
    source_type: str = "Public Web Page",
    manual_title: Optional[str] = None,
    manual_text: Optional[str] = None,
    allow_live_fetch: bool = False,
    storage: Optional[StorageBackend] = None,
) -> SourceSnapshot:
    """Collect or record a lawful public source snapshot with duplicate & near-duplicate detection."""
    clean_url = _validate_public_url(source_url)
    storage_backend = storage or get_storage_backend()
    settings = get_settings()

    extracted_text = ""
    title = (manual_title or "").strip()
    retrieval_method = "MANUAL_SNAPSHOT"
    limitations = "Snapshot recorded manually by authorised investigator."
    status = "Processed"

    if manual_text and manual_text.strip():
        extracted_text = manual_text.strip()
        if not title:
            title = clean_url
    elif allow_live_fetch:
        retrieval_method = "APPROVED_URL_FETCH"
        limitations = "Single-page public HTTP GET only; respects timeouts and does not bypass authentication."
        try:
            resp = httpx.get(
                clean_url,
                timeout=settings.OSINT_HTTP_TIMEOUT_SECONDS,
                follow_redirects=True,
                headers={"User-Agent": "TOI-Investigation-PoC/1.0 (+lawful-public-osint)"},
            )
            if resp.status_code != 200:
                status = f"HTTP_{resp.status_code}"
                limitations += f" Upstream returned HTTP {resp.status_code}."
                extracted_text = resp.text[:4000]
            else:
                soup = BeautifulSoup(resp.text, "html.parser")
                for tag in soup(["script", "style", "noscript"]):
                    tag.decompose()
                if not title and soup.title and soup.title.string:
                    title = soup.title.string.strip()[:255]
                extracted_text = re.sub(r"\s+", " ", soup.get_text(" ")).strip()[:25000]
        except Exception as exc:
            status = "Fetch Failed"
            limitations += f" Network retrieval failed safely: {exc}"
            extracted_text = f"[Retrieval failed safely: {exc}]"
    else:
        raise ValueError(
            "Live URL fetching is disabled or no manual page text was provided. "
            "Enable live OSINT queries in System Settings or supply extracted text."
        )

    if not title:
        title = clean_url[:255]

    content_bytes = extracted_text.encode("utf-8")
    c_sha = compute_sha256(content_bytes)
    t_fp = _text_fingerprint(extracted_text)

    # Duplicate & near-duplicate detection across existing snapshots in this investigation
    existing = db.scalars(
        select(SourceSnapshot).where(SourceSnapshot.investigation_id == investigation.id)
    ).all()
    dup_of_id: Optional[int] = None
    best_sim: Optional[float] = None
    for ex in existing:
        if ex.content_sha256 == c_sha or ex.text_fingerprint == t_fp:
            dup_of_id = ex.id
            best_sim = 1.0
            break
        if extracted_text and ex.extracted_text:
            ratio = SequenceMatcher(None, extracted_text[:4000], ex.extracted_text[:4000]).ratio()
            if ratio >= 0.78 and (best_sim is None or ratio > best_sim):
                dup_of_id = ex.id
                best_sim = round(ratio, 3)

    code = generate_sequence_code(db, SourceSnapshot, SourceSnapshot.snapshot_code, "SNP")
    storage_key = storage_backend.save_derived("osint_snapshots", f"{code}.txt", content_bytes)

    snap = SourceSnapshot(
        snapshot_code=code,
        investigation_id=investigation.id,
        source_url=clean_url,
        source_title=title[:255],
        source_type=source_type,
        retrieval_method=retrieval_method,
        extracted_text=extracted_text,
        content_sha256=c_sha,
        text_fingerprint=t_fp,
        collection_timestamp=datetime.now(timezone.utc),
        source_limitations=limitations,
        processing_status=status,
        verification_status="Pending Verification",
        is_duplicate_of_id=dup_of_id,
        near_duplicate_similarity=best_sim,
        storage_key=storage_key,
        is_synthetic=investigation.is_synthetic,
        collected_by_id=actor.id,
    )
    db.add(snap)
    db.flush()
    return snap
