from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session


def generate_sequence_code(db: Session, model_cls, code_column, prefix: str) -> str:
    """Generate human-readable sequential IDs like TOI-2026-0001, including unflushed session items."""
    year = datetime.now(timezone.utc).year
    pattern = f"{prefix}-{year}-%"
    existing = list(db.scalars(select(code_column).where(code_column.like(pattern))).all())

    col_attr = code_column.key
    for pending in db.new:
        if isinstance(pending, model_cls):
            val = getattr(pending, col_attr, None)
            if val and str(val).startswith(f"{prefix}-{year}-"):
                existing.append(val)

    max_num = 0
    for code in existing:
        try:
            num = int(str(code).rsplit("-", 1)[-1])
            if num > max_num:
                max_num = num
        except ValueError:
            continue
    return f"{prefix}-{year}-{max_num + 1:04d}"
