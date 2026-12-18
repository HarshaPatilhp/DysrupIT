import math
import re
from collections import Counter
from datetime import datetime, timezone
from difflib import SequenceMatcher
from typing import Any, Optional

import networkx as nx
import numpy as np
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.ids import generate_sequence_code
from app.core.storage import StorageBackend, get_storage_backend
from app.models.forensic import Evidence, ForensicExamination
from app.models.intelligence import (
    CandidateRelationship,
    EntityOccurrence,
    EvidenceDerivedArtifact,
    ExtractedEntity,
    ProcessingJob,
    RelationshipReview,
    RelationshipSignal,
    SourceSnapshot,
)
from app.models.investigation import Investigation
from app.models.osint import EvidenceOSINTLink, OSINTFinding
from app.services.forensiclens_service import extract_document_text_segments, hamming_distance_hex


LOCATION_ALIASES: dict[str, str] = {
    "bangalore": "Bengaluru",
    "bengaluru": "Bengaluru",
    "bombay": "Mumbai",
    "mumbai": "Mumbai",
    "calcutta": "Kolkata",
    "kolkata": "Kolkata",
    "madras": "Chennai",
    "chennai": "Chennai",
    "new delhi": "Delhi",
    "delhi": "Delhi",
    "nyc": "New York City",
    "new york": "New York City",
    "sf": "San Francisco",
    "san francisco": "San Francisco",
    "london": "London",
    "singapore": "Singapore",
}

MONTH_MAP = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6,
    "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}

IPV4_RE = re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b")
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
DOMAIN_RE = re.compile(r"\b(?:[a-zA-Z0-9-]+\.)+(?:com|org|net|edu|gov|io|co|uk|in|example|test)\b")
REF_ID_RE = re.compile(r"\b(?:INV|ALRT|TOI|APEX|EVD|CASE|REF|RPT)-[A-Z0-9-]{2,24}\b|\b#[A-Z]{2,8}-\d{2,8}\b")
ORG_RE = re.compile(
    r"\b([A-Z][A-Za-z0-9&.\- ]{2,48}\s+(?:Ltd\.?|Limited|LLC|Inc\.?|Corp\.?|Corporation|GmbH|Clearing|Systems|Services))\b"
)
ISO_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})(?:[T ](\d{2}:\d{2}:\d{2})(?:Z|[+-]\d{2}:?\d{2})?)?\b")
SLASH_DATE_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
MONTH_YEAR_RE = re.compile(
    r"\b(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+(\d{4})\b",
    re.IGNORECASE,
)


def normalise_entity_value(entity_type: str, original: str) -> tuple[str, bool]:
    """Return (normalised_value, is_uncertain_date)."""
    val = original.strip()
    if entity_type == "LOCATION":
        return LOCATION_ALIASES.get(val.lower(), val.title()), False
    if entity_type in {"DOMAIN", "EMAIL"}:
        return val.lower(), False
    if entity_type == "REFERENCE":
        return val.lstrip("#").upper(), False
    if entity_type == "ORGANISATION":
        cleaned = re.sub(r"\s+", " ", val).strip(" .,")
        cleaned = re.sub(r"\bLimited\b", "Ltd.", cleaned, flags=re.IGNORECASE)
        return cleaned, False
    if entity_type == "DATE":
        m_iso = ISO_DATE_RE.fullmatch(val)
        if m_iso:
            return m_iso.group(1), False
        m_slash = SLASH_DATE_RE.fullmatch(val)
        if m_slash:
            d, m, y = int(m_slash.group(1)), int(m_slash.group(2)), int(m_slash.group(3))
            if 1 <= m <= 12 and 1 <= d <= 31:
                return f"{y:04d}-{m:02d}-{d:02d}", False
        m_my = MONTH_YEAR_RE.fullmatch(val)
        if m_my:
            mon = MONTH_MAP.get(m_my.group(1).lower())
            yr = int(m_my.group(2))
            if mon:
                return f"{yr:04d}-{mon:02d} (uncertain day)", True
        return val, True
    return val, False


def extract_entities_from_text(text: str) -> list[dict[str, Any]]:
    """Extract candidate entities (dates, locations, organisations, domains, IPs, emails, references)."""
    if not text:
        return []
    found: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()

    def _add(etype: str, orig: str):
        norm, uncertain = normalise_entity_value(etype, orig)
        key = (etype, f"{orig.strip()}->{norm}")
        if key not in seen_pairs:
            seen_pairs.add(key)
            found.append(
                {
                    "entity_type": etype,
                    "original_value": orig.strip(),
                    "normalised_value": norm,
                    "is_uncertain_date": uncertain,
                }
            )

    for m in IPV4_RE.finditer(text):
        _add("IP", m.group(0))
    for m in EMAIL_RE.finditer(text):
        _add("EMAIL", m.group(0))
    for m in DOMAIN_RE.finditer(text):
        _add("DOMAIN", m.group(0))
    for m in REF_ID_RE.finditer(text):
        _add("REFERENCE", m.group(0))
    for m in ORG_RE.finditer(text):
        _add("ORGANISATION", m.group(1))
    for m in ISO_DATE_RE.finditer(text):
        _add("DATE", m.group(0))
    for m in SLASH_DATE_RE.finditer(text):
        _add("DATE", m.group(0))
    for m in MONTH_YEAR_RE.finditer(text):
        _add("DATE", m.group(0))

    lower_text = text.lower()
    for alias in LOCATION_ALIASES:
        if re.search(rf"\b{re.escape(alias)}\b", lower_text):
            # Capture original casing from text
            m = re.search(rf"\b({re.escape(alias)})\b", text, re.IGNORECASE)
            if m:
                _add("LOCATION", m.group(1))

    return found


def compute_tfidf_cosine(text_a: str, text_b: str) -> float:
    """Compute exact TF-IDF cosine similarity between two texts using pure Python + NumPy."""
    toks_a = re.findall(r"[a-z0-9]{2,}", text_a.lower())
    toks_b = re.findall(r"[a-z0-9]{2,}", text_b.lower())
    if not toks_a or not toks_b:
        return 0.0
    vocab = sorted(set(toks_a) | set(toks_b))
    tf_a = Counter(toks_a)
    tf_b = Counter(toks_b)
    vec_a = np.zeros(len(vocab), dtype=np.float64)
    vec_b = np.zeros(len(vocab), dtype=np.float64)
    for i, term in enumerate(vocab):
        df = (1 if tf_a[term] > 0 else 0) + (1 if tf_b[term] > 0 else 0)
        idf = math.log((2.0 + 1.0) / (df + 1.0)) + 1.0
        vec_a[i] = tf_a[term] * idf
        vec_b[i] = tf_b[term] * idf
    denom = float(np.linalg.norm(vec_a) * np.linalg.norm(vec_b))
    if denom == 0.0:
        return 0.0
    return round(float(np.dot(vec_a, vec_b) / denom), 4)


def run_entity_extraction_for_investigation(
    db: Session,
    *,
    investigation_id: int,
    storage: Optional[StorageBackend] = None,
) -> dict[str, Any]:
    """Extract & normalise entities from all evidence & OSINT findings in an investigation."""
    storage_backend = storage or get_storage_backend()

    # Rebuild investigation entity index cleanly so re-runs stay idempotent
    db.execute(delete(EntityOccurrence).where(EntityOccurrence.investigation_id == investigation_id))
    db.execute(delete(ExtractedEntity).where(ExtractedEntity.investigation_id == investigation_id))
    db.flush()

    entity_cache: dict[tuple[str, str], ExtractedEntity] = {}
    record_texts: dict[tuple[str, int], dict[str, Any]] = {}

    def _register_entity(
        etype: str,
        orig: str,
        norm: str,
        uncertain: bool,
        src_type: str,
        src_id: int,
        src_code: str,
        src_loc: str,
        snippet: str,
    ):
        key = (etype, norm)
        ent = entity_cache.get(key)
        if not ent:
            ent = ExtractedEntity(
                entity_code=generate_sequence_code(db, ExtractedEntity, ExtractedEntity.entity_code, "ENT"),
                investigation_id=investigation_id,
                entity_type=etype,
                original_value=orig,
                normalised_value=norm,
                is_uncertain_date=uncertain,
                extraction_method="ForensicLens+TOI-NLP/Regex",
                confidence_note="Candidate extraction requiring human verification",
            )
            db.add(ent)
            db.flush()
            entity_cache[key] = ent

        db.add(
            EntityOccurrence(
                entity_id=ent.id,
                investigation_id=investigation_id,
                source_record_type=src_type,
                source_record_id=src_id,
                source_record_code=src_code,
                source_location=src_loc[:255],
                snippet=snippet[:500],
            )
        )

    evidence_rows = db.scalars(
        select(Evidence).where(Evidence.investigation_id == investigation_id).order_by(Evidence.id.asc())
    ).all()
    for ev in evidence_rows:
        segments: list[dict[str, Any]] = [
            {"location": f"metadata:{ev.original_filename}", "text": f"{ev.description} {ev.source_info} {ev.remarks}"}
        ]
        if storage_backend.exists(ev.storage_key):
            try:
                parsed = extract_document_text_segments(
                    filename=ev.original_filename,
                    extension=ev.file_extension,
                    content=storage_backend.read_original(ev.storage_key),
                    run_ocr=False,
                )
                segments.extend(parsed["segments"])
            except Exception:
                pass
        # Also include any stored OCR derived artifacts
        ocr_arts = db.scalars(
            select(EvidenceDerivedArtifact).where(
                EvidenceDerivedArtifact.evidence_id == ev.id,
                EvidenceDerivedArtifact.artifact_type == "OCR_TEXT",
            )
        ).all()
        for art in ocr_arts:
            try:
                txt = storage_backend.read_derived(art.storage_key).decode("utf-8", errors="ignore")
                segments.append({"location": art.source_reference, "text": txt})
            except Exception:
                pass

        full_text = "\n".join(s["text"] for s in segments)
        record_texts[("EVIDENCE", ev.id)] = {
            "code": ev.evidence_code,
            "label": ev.original_filename,
            "text": full_text,
            "phash": (ev.file_metadata_json or {}).get("perceptual_hashes", {}).get("phash"),
            "sha256": ev.sha256_hash,
            "timestamp": ev.collection_date,
        }
        for seg in segments:
            for item in extract_entities_from_text(seg["text"]):
                _register_entity(
                    item["entity_type"],
                    item["original_value"],
                    item["normalised_value"],
                    item["is_uncertain_date"],
                    "EVIDENCE",
                    ev.id,
                    ev.evidence_code,
                    seg["location"],
                    seg["text"][:220],
                )

    osint_rows = db.scalars(
        select(OSINTFinding).where(OSINTFinding.investigation_id == investigation_id).order_by(OSINTFinding.id.asc())
    ).all()
    for fnd in osint_rows:
        txt = f"{fnd.title}\n{fnd.retrieved_info}\n{fnd.relevance_notes}"
        record_texts[("OSINT_FINDING", fnd.id)] = {
            "code": fnd.finding_code,
            "label": fnd.title,
            "text": txt,
            "url": fnd.source_url,
            "verification_status": fnd.verification_status,
            "origin_type": fnd.origin_type,
            "timestamp": fnd.publication_timestamp or fnd.collection_timestamp,
        }
        for item in extract_entities_from_text(txt):
            _register_entity(
                item["entity_type"],
                item["original_value"],
                item["normalised_value"],
                item["is_uncertain_date"],
                "OSINT_FINDING",
                fnd.id,
                fnd.finding_code,
                fnd.source_url or fnd.source_name,
                fnd.retrieved_info[:220],
            )

    db.flush()
    return {
        "entities_count": len(entity_cache),
        "record_texts": record_texts,
        "entities": list(entity_cache.values()),
    }


def run_multimodal_correlation(
    db: Session,
    *,
    investigation_id: int,
    storage: Optional[StorageBackend] = None,
) -> list[CandidateRelationship]:
    """Generate explainable candidate relationships combining identifier, text, visual, and temporal signals."""
    extraction = run_entity_extraction_for_investigation(
        db, investigation_id=investigation_id, storage=storage
    )
    record_texts: dict[tuple[str, int], dict[str, Any]] = extraction["record_texts"]

    # Map each record to its normalised entities
    rec_entities: dict[tuple[str, int], dict[str, list[str]]] = {}
    occurrences = db.scalars(
        select(EntityOccurrence).where(EntityOccurrence.investigation_id == investigation_id)
    ).all()
    for occ in occurrences:
        rkey = (occ.source_record_type, occ.source_record_id)
        rec_entities.setdefault(rkey, {}).setdefault(occ.entity.entity_type, []).append(
            occ.entity.normalised_value
        )

    # Preserve existing human review statuses by (source_code, target_code)
    existing_rels = db.scalars(
        select(CandidateRelationship).where(CandidateRelationship.investigation_id == investigation_id)
    ).all()
    preserved_reviews: dict[tuple[str, str], str] = {
        tuple(sorted((r.source_code, r.target_code))): r.review_status for r in existing_rels
    }
    # Only replace Unresolved relationships; keep reviewed relationships intact or update signals
    db.execute(
        delete(CandidateRelationship).where(
            CandidateRelationship.investigation_id == investigation_id,
            CandidateRelationship.review_status == "Unresolved",
        )
    )
    db.flush()

    existing_reviewed_pairs = {
        tuple(sorted((r.source_code, r.target_code)))
        for r in db.scalars(
            select(CandidateRelationship).where(CandidateRelationship.investigation_id == investigation_id)
        ).all()
    }

    records = list(record_texts.items())
    created: list[CandidateRelationship] = []

    for i in range(len(records)):
        (type_a, id_a), meta_a = records[i]
        for j in range(i + 1, len(records)):
            (type_b, id_b), meta_b = records[j]
            pair_key = tuple(sorted((meta_a["code"], meta_b["code"])))
            if pair_key in existing_reviewed_pairs:
                continue

            signals: list[dict[str, Any]] = []
            supporting: list[str] = []
            contradictory: list[str] = []

            ents_a = rec_entities.get((type_a, id_a), {})
            ents_b = rec_entities.get((type_b, id_b), {})

            # 1. Identifier & Entity Matching (with accidental-match safeguard)
            id_types = ("DOMAIN", "IP", "EMAIL", "REFERENCE", "ORGANISATION", "LOCATION")
            shared_identifiers: list[tuple[str, str]] = []
            for itype in id_types:
                overlap = sorted(set(ents_a.get(itype, [])) & set(ents_b.get(itype, [])))
                for val in overlap:
                    shared_identifiers.append((itype, val))

            id_score = 0.0
            if shared_identifiers:
                # Safeguard: 1 generic location alone is weak; multiple identifiers or domain+IP is stronger
                strong_count = sum(1 for t, _ in shared_identifiers if t in {"DOMAIN", "IP", "EMAIL", "REFERENCE"})
                id_score = min(1.0, 0.45 * strong_count + 0.25 * (len(shared_identifiers) - strong_count))
                for itype, val in shared_identifiers[:5]:
                    signals.append(
                        {
                            "signal_type": "IDENTIFIER" if itype in {"DOMAIN", "IP", "EMAIL", "REFERENCE"} else "ENTITY",
                            "signal_name": f"Shared {itype}",
                            "signal_score": 0.9 if itype in {"DOMAIN", "IP", "EMAIL", "REFERENCE"} else 0.55,
                            "evidence_detail": f"Both records reference normalised {itype} '{val}'.",
                            "source_reference": f"{meta_a['code']} <-> {meta_b['code']}",
                        }
                    )
                    supporting.append(f"Shared {itype}: {val}")
                if strong_count == 0 and len(shared_identifiers) == 1:
                    contradictory.append(
                        "Accidental-match safeguard: single shared entity/location alone does not establish same-event identity."
                    )

            # 2. Text Similarity (TF-IDF Cosine + Near-Duplicate SequenceMatcher)
            tfidf_sim = compute_tfidf_cosine(meta_a["text"], meta_b["text"])
            seq_sim = 0.0
            if meta_a["text"] and meta_b["text"]:
                seq_sim = round(SequenceMatcher(None, meta_a["text"][:2000], meta_b["text"][:2000]).ratio(), 4)
            text_score = max(tfidf_sim, seq_sim)
            if text_score >= 0.18:
                signals.append(
                    {
                        "signal_type": "TEXT",
                        "signal_name": "TF-IDF Cosine / Near-Duplicate Text Similarity",
                        "signal_score": text_score,
                        "evidence_detail": f"TF-IDF cosine={tfidf_sim:.3f}, sequence ratio={seq_sim:.3f}.",
                        "source_reference": f"{meta_a['code']} <-> {meta_b['code']}",
                    }
                )
                supporting.append(f"Textual similarity score {text_score:.3f}")

            # 3. Visual Similarity (pHash / exact SHA-256)
            visual_score = 0.0
            if type_a == "EVIDENCE" and type_b == "EVIDENCE":
                if meta_a.get("sha256") and meta_a.get("sha256") == meta_b.get("sha256"):
                    visual_score = 1.0
                    signals.append(
                        {
                            "signal_type": "VISUAL",
                            "signal_name": "Exact SHA-256 File Duplicate",
                            "signal_score": 1.0,
                            "evidence_detail": "Both evidence files share identical SHA-256 digest.",
                            "source_reference": f"{meta_a['code']} <-> {meta_b['code']}",
                        }
                    )
                    supporting.append("Exact SHA-256 binary duplicate")
                elif meta_a.get("phash") and meta_b.get("phash"):
                    dist = hamming_distance_hex(meta_a["phash"], meta_b["phash"])
                    if dist <= 12:
                        visual_score = round(max(0.0, 1.0 - dist / 64.0), 3)
                        signals.append(
                            {
                                "signal_type": "VISUAL",
                                "signal_name": "Perceptual Hash (pHash) Similarity",
                                "signal_score": visual_score,
                                "evidence_detail": f"pHash Hamming distance={dist} (<=12 threshold).",
                                "source_reference": f"{meta_a['code']} <-> {meta_b['code']}",
                            }
                        )
                        supporting.append(f"Visual pHash similarity (distance={dist})")

            # 4. Temporal Analysis & Contradiction Detection
            temporal_score = 0.0
            dates_a = set(ents_a.get("DATE", []))
            dates_b = set(ents_b.get("DATE", []))
            shared_dates = sorted(dates_a & dates_b)
            if shared_dates:
                temporal_score = 0.85
                signals.append(
                    {
                        "signal_type": "TEMPORAL",
                        "signal_name": "Overlapping Extracted Date",
                        "signal_score": 0.85,
                        "evidence_detail": f"Both records reference date(s): {', '.join(shared_dates[:3])}.",
                        "source_reference": f"{meta_a['code']} <-> {meta_b['code']}",
                    }
                )
                supporting.append(f"Overlapping date reference: {', '.join(shared_dates[:3])}")
            elif meta_a.get("timestamp") and meta_b.get("timestamp"):
                ts_a = meta_a["timestamp"]
                ts_b = meta_b["timestamp"]
                if ts_a.tzinfo is None:
                    ts_a = ts_a.replace(tzinfo=timezone.utc)
                if ts_b.tzinfo is None:
                    ts_b = ts_b.replace(tzinfo=timezone.utc)
                days_diff = abs((ts_a - ts_b).total_seconds()) / 86400.0
                if days_diff <= 14.0:
                    temporal_score = round(max(0.2, 1.0 - days_diff / 20.0), 3)
                    signals.append(
                        {
                            "signal_type": "TEMPORAL",
                            "signal_name": "Temporal Window Proximity",
                            "signal_score": temporal_score,
                            "evidence_detail": f"Record timestamps fall within {days_diff:.1f} days of each other.",
                            "source_reference": f"{meta_a['code']} <-> {meta_b['code']}",
                        }
                    )
                    supporting.append(f"Timestamps within {days_diff:.1f} days")

            # Check for contradictory date or verification flags
            if dates_a and dates_b and not shared_dates and any("uncertain" not in d for d in dates_a) and any("uncertain" not in d for d in dates_b):
                contradictory.append(
                    f"Extracted dates differ between {meta_a['code']} ({sorted(dates_a)[0]}) and {meta_b['code']} ({sorted(dates_b)[0]})."
                )
            for meta_x in (meta_a, meta_b):
                if meta_x.get("verification_status") in {"Pending Verification", "Unverified", "Disputed"}:
                    contradictory.append(
                        f"{meta_x['code']} has OSINT verification status '{meta_x['verification_status']}' (not yet verified fact)."
                    )

            # Composite weighted score (transparent formula, never arbitrary %)
            composite = round(
                min(1.0, 0.40 * id_score + 0.25 * text_score + 0.20 * visual_score + 0.15 * temporal_score),
                4,
            )
            if not signals or composite < 0.15:
                continue

            if visual_score >= 0.8:
                rel_type = "VISUAL_SIMILARITY"
            elif id_score >= 0.4 and text_score >= 0.18:
                rel_type = "MULTIMODAL_LEAD"
            elif id_score > 0:
                rel_type = "SHARED_IDENTIFIER"
            elif text_score >= 0.25:
                rel_type = "TEXT_SIMILARITY"
            else:
                rel_type = "TEMPORAL_OVERLAP"

            explanation = (
                f"Candidate investigative lead generated by combining {len(signals)} signal(s): "
                + "; ".join(s["signal_name"] for s in signals)
                + ". This lead requires human review and does not constitute proof."
            )

            rel = CandidateRelationship(
                relationship_code=generate_sequence_code(
                    db, CandidateRelationship, CandidateRelationship.relationship_code, "REL"
                ),
                investigation_id=investigation_id,
                source_type=type_a,
                source_id=id_a,
                source_code=meta_a["code"],
                source_label=meta_a["label"][:255],
                target_type=type_b,
                target_id=id_b,
                target_code=meta_b["code"],
                target_label=meta_b["label"][:255],
                relationship_type=rel_type,
                similarity_score=composite,
                scoring_methodology="Weighted Composite: 0.40*Identifier + 0.25*TF-IDF/Text + 0.20*Visual + 0.15*Temporal",
                explanation=explanation,
                supporting_info_json=supporting,
                contradictory_info_json=contradictory,
                has_contradiction=len(contradictory) > 0,
                review_status=preserved_reviews.get(pair_key, "Unresolved"),
            )
            db.add(rel)
            db.flush()

            for sig in signals:
                db.add(
                    RelationshipSignal(
                        relationship_id=rel.id,
                        signal_type=sig["signal_type"],
                        signal_name=sig["signal_name"],
                        signal_score=sig["signal_score"],
                        evidence_detail=sig["evidence_detail"],
                        source_reference=sig["source_reference"],
                    )
                )
            created.append(rel)

    db.flush()
    return created


def build_investigation_graph(db: Session, investigation: Investigation) -> dict[str, Any]:
    """Build a NetworkX graph of investigation records, entities, and explainable candidate relationships."""
    G = nx.MultiDiGraph()
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []

    inv_node_id = f"INV-{investigation.id}"
    nodes[inv_node_id] = {
        "id": inv_node_id,
        "node_type": "Investigation",
        "code": investigation.investigation_code,
        "label": investigation.title[:48],
        "status": investigation.status,
        "link_path": f"/investigations/{investigation.id}",
    }
    G.add_node(inv_node_id, node_type="Investigation")

    evidence_rows = db.scalars(select(Evidence).where(Evidence.investigation_id == investigation.id)).all()
    for ev in evidence_rows:
        nid = f"EVIDENCE-{ev.id}"
        nodes[nid] = {
            "id": nid,
            "node_type": "Evidence",
            "code": ev.evidence_code,
            "label": ev.original_filename,
            "status": ev.integrity_status,
            "link_path": f"/forensics/examinations/{ev.id}",
        }
        G.add_node(nid, node_type="Evidence")
        G.add_edge(inv_node_id, nid, edge_type="HAS_EVIDENCE")
        edges.append(
            {
                "id": f"edge-inv-ev-{ev.id}",
                "source": inv_node_id,
                "target": nid,
                "edge_type": "HAS_EVIDENCE",
                "label": "Evidence",
                "review_status": "Verified",
                "score": 1.0,
            }
        )

    osint_rows = db.scalars(select(OSINTFinding).where(OSINTFinding.investigation_id == investigation.id)).all()
    for fnd in osint_rows:
        nid = f"OSINT_FINDING-{fnd.id}"
        nodes[nid] = {
            "id": nid,
            "node_type": "OSINTFinding",
            "code": fnd.finding_code,
            "label": fnd.title[:48],
            "status": fnd.verification_status,
            "origin_type": fnd.origin_type,
            "link_path": "/osint/findings",
        }
        G.add_node(nid, node_type="OSINTFinding")
        G.add_edge(inv_node_id, nid, edge_type="HAS_OSINT")
        edges.append(
            {
                "id": f"edge-inv-osint-{fnd.id}",
                "source": inv_node_id,
                "target": nid,
                "edge_type": "HAS_OSINT",
                "label": fnd.origin_type,
                "review_status": fnd.verification_status,
                "score": 1.0,
            }
        )

    # Entities shared by >= 1 record
    entities = db.scalars(
        select(ExtractedEntity).where(ExtractedEntity.investigation_id == investigation.id)
    ).all()
    for ent in entities:
        nid = f"ENTITY-{ent.id}"
        nodes[nid] = {
            "id": nid,
            "node_type": "Entity",
            "code": ent.entity_code,
            "label": f"{ent.entity_type}: {ent.normalised_value}",
            "original_value": ent.original_value,
            "normalised_value": ent.normalised_value,
            "status": "Candidate",
            "link_path": f"/investigations/{investigation.id}",
        }
        G.add_node(nid, node_type="Entity")
        for occ in ent.occurrences:
            src_nid = f"{occ.source_record_type}-{occ.source_record_id}"
            if src_nid in nodes:
                G.add_edge(src_nid, nid, edge_type="MENTIONS_ENTITY")
                edges.append(
                    {
                        "id": f"edge-occ-{occ.id}",
                        "source": src_nid,
                        "target": nid,
                        "edge_type": "MENTIONS_ENTITY",
                        "label": occ.source_location[:32],
                        "review_status": "Extracted",
                        "score": 1.0,
                    }
                )

    # Candidate Relationships
    rels = db.scalars(
        select(CandidateRelationship).where(CandidateRelationship.investigation_id == investigation.id)
    ).all()
    for rel in rels:
        src_nid = f"{rel.source_type}-{rel.source_id}"
        tgt_nid = f"{rel.target_type}-{rel.target_id}"
        if src_nid in nodes and tgt_nid in nodes:
            G.add_edge(src_nid, tgt_nid, edge_type=rel.relationship_type)
            edges.append(
                {
                    "id": f"rel-{rel.id}",
                    "relationship_id": rel.id,
                    "relationship_code": rel.relationship_code,
                    "source": src_nid,
                    "target": tgt_nid,
                    "edge_type": rel.relationship_type,
                    "label": f"{rel.relationship_type} ({rel.similarity_score:.2f})",
                    "review_status": rel.review_status,
                    "has_contradiction": rel.has_contradiction,
                    "score": rel.similarity_score,
                }
            )

    # Manual Evidence-OSINT Links
    links = db.scalars(
        select(EvidenceOSINTLink).where(EvidenceOSINTLink.investigation_id == investigation.id)
    ).all()
    for lnk in links:
        src_nid = f"EVIDENCE-{lnk.evidence_id}"
        tgt_nid = f"OSINT_FINDING-{lnk.osint_finding_id}"
        if src_nid in nodes and tgt_nid in nodes:
            G.add_edge(src_nid, tgt_nid, edge_type="ANALYST_LINK")
            edges.append(
                {
                    "id": f"lnk-{lnk.id}",
                    "source": src_nid,
                    "target": tgt_nid,
                    "edge_type": "ANALYST_LINK",
                    "label": "Analyst Link",
                    "review_status": "Confirmed for investigative relevance",
                    "score": 1.0,
                }
            )

    centrality = nx.degree_centrality(G) if G.number_of_nodes() > 1 else {}
    for nid, n_obj in nodes.items():
        n_obj["degree"] = G.degree(nid)
        n_obj["centrality"] = round(float(centrality.get(nid, 0.0)), 4)

    return {
        "investigation_id": investigation.id,
        "investigation_code": investigation.investigation_code,
        "stats": {
            "node_count": G.number_of_nodes(),
            "edge_count": G.number_of_edges(),
            "candidate_relationship_count": len(rels),
            "entity_count": len(entities),
        },
        "nodes": list(nodes.values()),
        "edges": edges,
    }


def build_intelligence_timeline(db: Session, investigation: Investigation) -> list[dict[str, Any]]:
    """Build chronological intelligence timeline strictly separating collection, publication, and extracted event dates."""
    events: list[dict[str, Any]] = []

    for ev in db.scalars(select(Evidence).where(Evidence.investigation_id == investigation.id)).all():
        events.append(
            {
                "timestamp": ev.collection_date.isoformat(),
                "category": "EVIDENCE_COLLECTION",
                "date_kind": "COLLECTION_TIMESTAMP",
                "title": f"Evidence Collected: {ev.evidence_code} ({ev.original_filename})",
                "description": f"Source: {ev.source_info}",
                "source_code": ev.evidence_code,
                "link_path": f"/forensics/examinations/{ev.id}",
                "is_uncertain_date": False,
                "has_contradiction": False,
            }
        )
        events.append(
            {
                "timestamp": ev.upload_timestamp.isoformat(),
                "category": "EVIDENCE_REGISTRATION",
                "date_kind": "REGISTRATION_TIMESTAMP",
                "title": f"Evidence Registered & Hashed: {ev.evidence_code}",
                "description": f"SHA-256 baseline {ev.sha256_hash[:18]}... recorded.",
                "source_code": ev.evidence_code,
                "link_path": f"/forensics/examinations/{ev.id}",
                "is_uncertain_date": False,
                "has_contradiction": ev.integrity_status != "Verified",
            }
        )

    for ex in db.scalars(
        select(ForensicExamination).where(ForensicExamination.investigation_id == investigation.id)
    ).all():
        events.append(
            {
                "timestamp": ex.started_at.isoformat(),
                "category": "FORENSIC_EXAMINATION",
                "date_kind": "EXAMINATION_TIMESTAMP",
                "title": f"Forensic Examination {ex.exam_code} ({ex.status})",
                "description": ex.summary or ex.examiner_observations or "Static forensic inspection.",
                "source_code": ex.exam_code,
                "link_path": f"/forensics/examinations/{ex.evidence_id}",
                "is_uncertain_date": False,
                "has_contradiction": not ex.integrity_verified,
            }
        )

    for fnd in db.scalars(select(OSINTFinding).where(OSINTFinding.investigation_id == investigation.id)).all():
        events.append(
            {
                "timestamp": fnd.collection_timestamp.isoformat(),
                "category": "OSINT_COLLECTION",
                "date_kind": "COLLECTION_TIMESTAMP",
                "title": f"OSINT Collected: {fnd.finding_code} ({fnd.origin_type})",
                "description": f"{fnd.title} — Source: {fnd.source_name}",
                "source_code": fnd.finding_code,
                "link_path": "/osint/findings",
                "is_uncertain_date": False,
                "has_contradiction": fnd.verification_status == "Disputed",
            }
        )
        if fnd.publication_timestamp:
            events.append(
                {
                    "timestamp": fnd.publication_timestamp.isoformat(),
                    "category": "OSINT_PUBLICATION",
                    "date_kind": "PUBLICATION_TIMESTAMP",
                    "title": f"Original Source Publication Date: {fnd.finding_code}",
                    "description": f"{fnd.title} (distinct from collection timestamp)",
                    "source_code": fnd.finding_code,
                    "link_path": "/osint/findings",
                    "is_uncertain_date": False,
                    "has_contradiction": False,
                }
            )

    # Extracted DATE entities
    date_entities = db.scalars(
        select(ExtractedEntity).where(
            ExtractedEntity.investigation_id == investigation.id,
            ExtractedEntity.entity_type == "DATE",
        )
    ).all()
    for ent in date_entities:
        # Only parse sortable ISO-like prefix for timeline placement; mark uncertain dates clearly
        m = re.match(r"^(\d{4}-\d{2}-\d{2})", ent.normalised_value)
        if m:
            ts_str = f"{m.group(1)}T00:00:00+00:00"
        else:
            m_ym = re.match(r"^(\d{4}-\d{2})", ent.normalised_value)
            ts_str = f"{m_ym.group(1)}-01T00:00:00+00:00" if m_ym else investigation.created_at.isoformat()
        occ_codes = ", ".join(sorted({o.source_record_code for o in ent.occurrences}))
        events.append(
            {
                "timestamp": ts_str,
                "category": "EXTRACTED_DATE",
                "date_kind": "EXTRACTED_EVENT_DATE",
                "title": f"Extracted Date Reference: {ent.original_value}",
                "description": f"Normalised: {ent.normalised_value} | Found in: {occ_codes}",
                "source_code": ent.entity_code,
                "link_path": f"/investigations/{investigation.id}",
                "is_uncertain_date": ent.is_uncertain_date,
                "has_contradiction": False,
            }
        )

    for rel in db.scalars(
        select(CandidateRelationship).where(CandidateRelationship.investigation_id == investigation.id)
    ).all():
        events.append(
            {
                "timestamp": rel.created_at.isoformat(),
                "category": "CANDIDATE_RELATIONSHIP",
                "date_kind": "CORRELATION_TIMESTAMP",
                "title": f"Candidate Lead {rel.relationship_code}: {rel.source_code} <-> {rel.target_code}",
                "description": f"{rel.relationship_type} (score={rel.similarity_score:.2f}, status={rel.review_status})",
                "source_code": rel.relationship_code,
                "link_path": f"/investigations/{investigation.id}",
                "is_uncertain_date": False,
                "has_contradiction": rel.has_contradiction,
            }
        )

    for rev in db.scalars(
        select(RelationshipReview).where(RelationshipReview.investigation_id == investigation.id)
    ).all():
        events.append(
            {
                "timestamp": rev.created_at.isoformat(),
                "category": "HUMAN_REVIEW",
                "date_kind": "HUMAN_REVIEW_TIMESTAMP",
                "title": f"Reviewer Decision: {rev.decision}",
                "description": f"{rev.reviewer.full_name}: {rev.remarks or 'No remarks'}",
                "source_code": f"REV-{rev.id}",
                "link_path": f"/investigations/{investigation.id}",
                "is_uncertain_date": False,
                "has_contradiction": rev.contradiction_reviewed,
            }
        )

    events.sort(key=lambda e: e["timestamp"], reverse=True)
    return events
