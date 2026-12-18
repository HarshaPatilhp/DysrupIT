import hashlib
import os
import re
import stat
from abc import ABC, abstractmethod
from pathlib import Path

from app.config import get_settings


def sanitize_filename(filename: str) -> str:
    """Reduce filename to safe basename without path traversal characters."""
    base = Path(filename or "upload.bin").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned[:160] or "evidence_file"


def compute_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


class StorageBackend(ABC):
    """Replaceable object/file storage abstraction separating immutable originals from derived outputs."""

    @abstractmethod
    def save_original(self, evidence_code: str, filename: str, content: bytes, sha256_hash: str) -> str:
        """Persist original evidence immutably and return a storage key."""

    @abstractmethod
    def read_original(self, storage_key: str) -> bytes:
        """Read original evidence bytes by storage key."""

    @abstractmethod
    def exists(self, storage_key: str) -> bool:
        """Check whether stored artifact exists."""

    @abstractmethod
    def save_derived(self, category: str, relative_name: str, content: bytes) -> str:
        """Persist derived outputs (reports, extracted thumbnails/artifacts) separately from originals."""

    @abstractmethod
    def read_derived(self, storage_key: str) -> bytes:
        """Read derived output bytes."""


class LocalImmutableFileStorage(StorageBackend):
    """Local filesystem storage keeping evidence originals separate and write-protected."""

    def __init__(self, root: Path):
        self.root = root.resolve()
        self.originals_dir = self.root / "evidence_originals"
        self.derived_dir = self.root / "derived"
        self.originals_dir.mkdir(parents=True, exist_ok=True)
        self.derived_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_safe(self, base: Path, storage_key: str) -> Path:
        target = (base / storage_key).resolve()
        if base not in target.parents and target != base:
            raise ValueError("Invalid storage key path traversal detected.")
        return target

    def save_original(self, evidence_code: str, filename: str, content: bytes, sha256_hash: str) -> str:
        safe_name = sanitize_filename(filename)
        rel_key = f"{evidence_code}/{sha256_hash[:16]}_{safe_name}"
        target = self._resolve_safe(self.originals_dir, rel_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            # Never overwrite an existing immutable original file
            existing_hash = compute_sha256(target.read_bytes())
            if existing_hash != sha256_hash:
                raise RuntimeError("Collision or integrity mismatch at immutable storage target.")
            return rel_key
        with open(target, "wb") as f:
            f.write(content)
        try:
            os.chmod(target, stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
        except OSError:
            pass
        return rel_key

    def read_original(self, storage_key: str) -> bytes:
        target = self._resolve_safe(self.originals_dir, storage_key)
        if not target.is_file():
            raise FileNotFoundError(f"Original evidence object missing: {storage_key}")
        return target.read_bytes()

    def exists(self, storage_key: str) -> bool:
        try:
            target = self._resolve_safe(self.originals_dir, storage_key)
            return target.is_file()
        except ValueError:
            return False

    def save_derived(self, category: str, relative_name: str, content: bytes) -> str:
        safe_category = re.sub(r"[^A-Za-z0-9_-]", "_", category)
        safe_name = sanitize_filename(relative_name)
        rel_key = f"{safe_category}/{safe_name}"
        target = self._resolve_safe(self.derived_dir, rel_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "wb") as f:
            f.write(content)
        return rel_key

    def read_derived(self, storage_key: str) -> bytes:
        target = self._resolve_safe(self.derived_dir, storage_key)
        if not target.is_file():
            raise FileNotFoundError(f"Derived artifact missing: {storage_key}")
        return target.read_bytes()


def get_storage_backend(root_override: Path | None = None) -> StorageBackend:
    settings = get_settings()
    root = root_override or settings.resolved_storage_root
    return LocalImmutableFileStorage(root=root)
