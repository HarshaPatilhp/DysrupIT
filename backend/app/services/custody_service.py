from typing import Optional
from sqlalchemy.orm import Session

from app.core.ids import generate_sequence_code
from app.models.auth import User
from app.models.forensic import ChainOfCustodyEvent, Evidence


def append_custody_event(
    db: Session,
    *,
    evidence: Evidence,
    event_type: str,
    actor: User,
    notes: str,
    integrity_status: Optional[str] = None,
    from_user_id: Optional[int] = None,
    to_user_id: Optional[int] = None,
    ip_address: Optional[str] = None,
) -> ChainOfCustodyEvent:
    """Append an immutable custody ledger entry for an evidence item."""
    event = ChainOfCustodyEvent(
        event_code=generate_sequence_code(db, ChainOfCustodyEvent, ChainOfCustodyEvent.event_code, "COC"),
        evidence_id=evidence.id,
        investigation_id=evidence.investigation_id,
        event_type=event_type,
        actor_id=actor.id,
        from_user_id=from_user_id,
        to_user_id=to_user_id,
        sha256_snapshot=evidence.sha256_hash,
        integrity_status=integrity_status or evidence.integrity_status,
        notes=notes,
        ip_address=ip_address,
    )
    db.add(event)
    db.flush()
    return event
