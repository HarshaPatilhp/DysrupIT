import csv
import io
import json
import re
from pathlib import Path
from typing import Any

from PIL import ExifTags, Image
from PyPDF2 import PdfReader


ALLOWED_EXTENSION_MIME_MAP = {
    ".pdf": {"application/pdf"},
    ".txt": {"text/plain", "application/octet-stream"},
    ".csv": {"text/csv", "application/csv", "text/plain", "application/vnd.ms-excel"},
    ".json": {"application/json", "text/json", "text/plain"},
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".mp4": {"video/mp4"},
    ".avi": {"video/x-msvideo", "video/avi"},
    ".mov": {"video/quicktime"},
}

DISALLOWED_EXECUTABLE_MAGICS = (
    b"MZ",        # Windows PE/EXE/DLL
    b"\x7fELF",   # Linux ELF
    b"\xfe\xed\xfa",  # Mach-O
    b"\xca\xfe\xba\xbe",
)

IPV4_RE = re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b")
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
URL_RE = re.compile(r"https?://[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+")
TIMESTAMP_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:?\d{2})?\b")


def validate_evidence_file(
    *,
    filename: str,
    content: bytes,
    declared_mime: str | None,
    allowed_extensions: list[str],
    max_bytes: int,
) -> tuple[str, str]:
    """Validate file extension, size, and magic header without executing content.

    Returns (normalized_extension, resolved_mime_type).
    """
    if not filename:
        raise ValueError("Evidence filename is required.")
    ext = Path(filename).suffix.lower()
    if ext not in allowed_extensions:
        raise ValueError(
            f"Unsupported file extension '{ext or 'none'}'. Allowed: {', '.join(allowed_extensions)}"
        )
    if not content:
        raise ValueError("Uploaded evidence file is empty (0 bytes).")
    if len(content) > max_bytes:
        raise ValueError(
            f"File exceeds maximum permitted upload size of {max_bytes // (1024 * 1024)} MB."
        )

    for magic in DISALLOWED_EXECUTABLE_MAGICS:
        if content.startswith(magic):
            raise ValueError("Executable or binary program headers are strictly prohibited.")

    if ext == ".pdf":
        if not content.lstrip().startswith(b"%PDF-"):
            raise ValueError("File extension is .pdf but content does not start with valid %PDF- header.")
        return ext, "application/pdf"

    if ext == ".png":
        if not content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("File extension is .png but content lacks PNG signature.")
        return ext, "image/png"

    if ext in {".jpg", ".jpeg"}:
        if not content.startswith(b"\xff\xd8\xff"):
            raise ValueError("File extension is .jpg/.jpeg but content lacks JPEG signature.")
        return ext, "image/jpeg"

    if ext in {".mp4", ".mov"}:
        if len(content) < 12 or content[4:8] != b"ftyp":
            raise ValueError(f"File extension is {ext} but content lacks ISO BMFF 'ftyp' container header.")
        return ext, "video/mp4" if ext == ".mp4" else "video/quicktime"

    if ext == ".avi":
        if len(content) < 12 or not (content.startswith(b"RIFF") and content[8:12] == b"AVI "):
            raise ValueError("File extension is .avi but content lacks RIFF/AVI container header.")
        return ext, "video/x-msvideo"

    if ext == ".json":
        try:
            text = content.decode("utf-8-sig")
            json.loads(text)
        except Exception as exc:
            raise ValueError(f"Invalid JSON evidence payload: {exc}") from exc
        return ext, "application/json"

    if ext in {".txt", ".csv"}:
        if b"\x00" in content[:4096]:
            raise ValueError(f"Null bytes detected in {ext} text evidence file.")
        try:
            content.decode("utf-8")
        except UnicodeDecodeError:
            try:
                content.decode("latin-1")
            except UnicodeDecodeError as exc:
                raise ValueError(f"Unable to decode {ext} file safely as text.") from exc
        return ext, "text/csv" if ext == ".csv" else "text/plain"

    return ext, declared_mime or "application/octet-stream"


def _safe_str(val: Any, limit: int = 300) -> str:
    text = str(val)
    if len(text) > limit:
        return text[:limit] + "...[truncated]"
    return text


def _json_depth(obj: Any, current: int = 0) -> int:
    if isinstance(obj, dict):
        if not obj:
            return current + 1
        return max(_json_depth(v, current + 1) for v in obj.values())
    if isinstance(obj, list):
        if not obj:
            return current + 1
        return max(_json_depth(v, current + 1) for v in obj[:50])
    return current


def extract_safe_metadata(
    *,
    filename: str,
    extension: str,
    mime_type: str,
    content: bytes,
    sha256_hash: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Safely extract static file metadata and automated indicators.

    Returns (extracted_metadata, automated_indicators).
    """
    base_meta: dict[str, Any] = {
        "file_name": Path(filename).name,
        "file_extension": extension,
        "detected_mime_type": mime_type,
        "file_size_bytes": len(content),
        "sha256": sha256_hash,
        "extraction_notice": "Automatically extracted static metadata (file was not executed).",
    }
    indicators: dict[str, Any] = {
        "epistemic_label": "AUTOMATED_EXTRACTION",
        "disclaimer": "Automatically extracted patterns/indicators require analyst verification.",
        "ipv4_addresses": [],
        "urls": [],
        "emails": [],
        "timestamps_detected": 0,
        "structural_flags": [],
    }

    if extension == ".pdf":
        reader = PdfReader(io.BytesIO(content), strict=False)
        raw_info = reader.metadata or {}
        pdf_info = {
            str(k).lstrip("/"): _safe_str(v)
            for k, v in raw_info.items()
            if v is not None
        }
        text_chunks: list[str] = []
        for idx, page in enumerate(reader.pages[:5]):
            try:
                page_txt = page.extract_text() or ""
                if page_txt:
                    text_chunks.append(page_txt)
            except Exception:
                continue
        combined_text = "\n".join(text_chunks)
        header_line = content[:32].decode("latin-1", errors="ignore").splitlines()[0]

        # Inspect root trailer dictionary keys without executing anything
        raw_ascii = content[:200000].decode("latin-1", errors="ignore")
        flags = []
        for token in ("/JavaScript", "/JS", "/OpenAction", "/Launch", "/EmbeddedFile"):
            if token in raw_ascii:
                flags.append(f"PDF dictionary token present: {token}")

        base_meta.update(
            {
                "pdf_header": header_line,
                "page_count": len(reader.pages),
                "is_encrypted": bool(reader.is_encrypted),
                "document_info": pdf_info,
                "creation_date_raw": pdf_info.get("CreationDate"),
                "modification_date_raw": pdf_info.get("ModDate"),
                "text_preview": _safe_str(combined_text.strip(), 1200),
            }
        )
        indicators["structural_flags"] = flags
        indicators["ipv4_addresses"] = sorted(set(IPV4_RE.findall(combined_text)))[:25]
        indicators["urls"] = sorted(set(URL_RE.findall(combined_text)))[:25]
        indicators["emails"] = sorted(set(EMAIL_RE.findall(combined_text)))[:25]
        indicators["timestamps_detected"] = len(TIMESTAMP_RE.findall(combined_text))

    elif extension in {".png", ".jpg", ".jpeg"}:
        with Image.open(io.BytesIO(content)) as img:
            exif_summary: dict[str, str] = {}
            has_gps_ifd = False
            try:
                exif = img.getexif()
                if exif:
                    for tag_id, val in exif.items():
                        tag_name = ExifTags.TAGS.get(tag_id, f"Tag_{tag_id}")
                        if tag_name == "GPSInfo":
                            has_gps_ifd = True
                        exif_summary[str(tag_name)] = _safe_str(val, 200)
            except Exception:
                pass

            png_text_chunks = {}
            if extension == ".png" and isinstance(img.info, dict):
                for k, v in img.info.items():
                    if isinstance(v, (str, int, float)):
                        png_text_chunks[str(k)] = _safe_str(v, 250)

            base_meta.update(
                {
                    "image_format": img.format,
                    "width_px": img.width,
                    "height_px": img.height,
                    "color_mode": img.mode,
                    "dpi": list(img.info["dpi"]) if isinstance(img.info.get("dpi"), tuple) else None,
                    "exif_tags": exif_summary,
                    "png_text_metadata": png_text_chunks,
                    "exif_datetime_original": exif_summary.get("DateTimeOriginal") or exif_summary.get("DateTime"),
                }
            )
            if has_gps_ifd:
                indicators["structural_flags"].append("EXIF GPS IFD tag present")
            if exif_summary.get("Software"):
                indicators["structural_flags"].append(f"Image Software tag: {exif_summary['Software']}")

    elif extension == ".json":
        text = content.decode("utf-8-sig")
        parsed = json.loads(text)
        top_keys = list(parsed.keys())[:40] if isinstance(parsed, dict) else []
        record_count = len(parsed) if isinstance(parsed, (list, dict)) else 1
        base_meta.update(
            {
                "encoding": "utf-8",
                "json_root_type": type(parsed).__name__,
                "top_level_keys": top_keys,
                "record_or_key_count": record_count,
                "nesting_depth": _json_depth(parsed),
                "preview": _safe_str(json.dumps(parsed, indent=2), 1400),
            }
        )
        indicators["ipv4_addresses"] = sorted(set(IPV4_RE.findall(text)))[:25]
        indicators["urls"] = sorted(set(URL_RE.findall(text)))[:25]
        indicators["emails"] = sorted(set(EMAIL_RE.findall(text)))[:25]
        indicators["timestamps_detected"] = len(TIMESTAMP_RE.findall(text))

    elif extension == ".csv":
        try:
            text = content.decode("utf-8-sig")
            encoding_used = "utf-8"
        except UnicodeDecodeError:
            text = content.decode("latin-1")
            encoding_used = "latin-1"

        sample = text[:4096]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
            delimiter = dialect.delimiter
        except csv.Error:
            delimiter = ","

        rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
        headers = rows[0] if rows else []
        data_rows = rows[1:] if len(rows) > 1 else []
        base_meta.update(
            {
                "encoding": encoding_used,
                "delimiter": delimiter,
                "total_rows_including_header": len(rows),
                "data_row_count": len(data_rows),
                "column_count": len(headers),
                "headers": [_safe_str(h, 80) for h in headers[:30]],
                "sample_rows": [[_safe_str(c, 80) for c in r[:20]] for r in data_rows[:5]],
            }
        )
        indicators["ipv4_addresses"] = sorted(set(IPV4_RE.findall(text)))[:25]
        indicators["urls"] = sorted(set(URL_RE.findall(text)))[:25]
        indicators["emails"] = sorted(set(EMAIL_RE.findall(text)))[:25]
        indicators["timestamps_detected"] = len(TIMESTAMP_RE.findall(text))

    elif extension == ".txt":
        try:
            text = content.decode("utf-8-sig")
            encoding_used = "utf-8"
        except UnicodeDecodeError:
            text = content.decode("latin-1")
            encoding_used = "latin-1"

        lines = text.splitlines()
        words = text.split()
        base_meta.update(
            {
                "encoding": encoding_used,
                "line_count": len(lines),
                "word_count": len(words),
                "character_count": len(text),
                "text_preview": _safe_str("\n".join(lines[:25]), 1400),
            }
        )
        indicators["ipv4_addresses"] = sorted(set(IPV4_RE.findall(text)))[:25]
        indicators["urls"] = sorted(set(URL_RE.findall(text)))[:25]
        indicators["emails"] = sorted(set(EMAIL_RE.findall(text)))[:25]
        indicators["timestamps_detected"] = len(TIMESTAMP_RE.findall(text))

    elif extension in {".mp4", ".avi", ".mov"}:
        import os
        import tempfile
        import cv2

        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=extension, delete=False) as tf:
                tf.write(content)
                tmp_path = tf.name
            cap = cv2.VideoCapture(tmp_path)
            if cap.isOpened():
                fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
                frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
                height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
                fourcc_int = int(cap.get(cv2.CAP_PROP_FOURCC) or 0)
                codec = "".join(chr((fourcc_int >> 8 * i) & 0xFF) for i in range(4)).strip("\x00")
                duration_sec = round(frame_count / fps, 3) if fps > 0 and frame_count > 0 else 0.0
                base_meta.update(
                    {
                        "container_extension": extension,
                        "codec_fourcc": codec or "unknown",
                        "width_px": width,
                        "height_px": height,
                        "fps": round(fps, 3),
                        "frame_count": frame_count,
                        "duration_seconds": duration_sec,
                    }
                )
            cap.release()
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.unlink(tmp_path)

    return base_meta, indicators
