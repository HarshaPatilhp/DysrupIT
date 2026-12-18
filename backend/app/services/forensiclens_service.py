import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from typing import Any, Optional

import cv2
import imagehash
import numpy as np
import pdfplumber
import pypdfium2 as pdfium
from PIL import Image, ImageChops, ImageEnhance
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.ids import generate_sequence_code
from app.core.storage import StorageBackend, compute_sha256, get_storage_backend
from app.models.auth import User
from app.models.forensic import Evidence
from app.models.intelligence import EvidenceDerivedArtifact, ProcessingJob
from app.services.custody_service import append_custody_event


FORENSICLENS_VERSION = "ForensicLens-1.0"


def hamming_distance_hex(h1: str, h2: str) -> int:
    try:
        return bin(int(h1, 16) ^ int(h2, 16)).count("1")
    except ValueError:
        return 64


def compute_image_hashes(img: Image.Image) -> dict[str, str]:
    rgb = img.convert("RGB")
    return {
        "phash": str(imagehash.phash(rgb)),
        "dhash": str(imagehash.dhash(rgb)),
        "ahash": str(imagehash.average_hash(rgb)),
    }


def _create_processing_job(
    db: Session,
    *,
    evidence: Evidence,
    job_type: str,
    tool_name: str,
    tool_version: str,
    duration_ms: int,
    summary_json: dict[str, Any],
    actor: Optional[User],
    status: str = "Completed",
    error_message: Optional[str] = None,
) -> ProcessingJob:
    job = ProcessingJob(
        job_code=generate_sequence_code(db, ProcessingJob, ProcessingJob.job_code, "JOB"),
        investigation_id=evidence.investigation_id,
        evidence_id=evidence.id,
        job_type=job_type,
        tool_name=tool_name,
        tool_version=tool_version,
        status=status,
        duration_ms=duration_ms,
        input_sha256=evidence.sha256_hash,
        summary_json=summary_json,
        error_message=error_message,
        triggered_by_id=actor.id if actor else None,
    )
    db.add(job)
    db.flush()
    return job


def _save_derived_artifact(
    db: Session,
    *,
    storage: StorageBackend,
    evidence: Evidence,
    job: ProcessingJob,
    artifact_type: str,
    filename: str,
    content: bytes,
    mime_type: str,
    source_reference: str,
    perceptual_hash: Optional[str] = None,
    metadata_json: Optional[dict[str, Any]] = None,
) -> EvidenceDerivedArtifact:
    code = generate_sequence_code(db, EvidenceDerivedArtifact, EvidenceDerivedArtifact.artifact_code, "ART")
    storage_key = storage.save_derived("forensics", f"{evidence.evidence_code}_{code}_{filename}", content)
    artifact = EvidenceDerivedArtifact(
        artifact_code=code,
        evidence_id=evidence.id,
        investigation_id=evidence.investigation_id,
        job_id=job.id,
        artifact_type=artifact_type,
        storage_key=storage_key,
        mime_type=mime_type,
        sha256_hash=compute_sha256(content),
        source_reference=source_reference,
        perceptual_hash=perceptual_hash,
        metadata_json=metadata_json or {},
    )
    db.add(artifact)
    db.flush()
    return artifact


def analyze_image_evidence(
    db: Session,
    *,
    evidence: Evidence,
    actor: Optional[User] = None,
    ela_quality: int = 90,
    ela_scale: int = 15,
    storage: Optional[StorageBackend] = None,
) -> dict[str, Any]:
    """Perform non-destructive image examination: perceptual hashing, duplicate check, compression indicators, and ELA."""
    if evidence.file_extension not in {".png", ".jpg", ".jpeg"}:
        raise ValueError(f"Evidence {evidence.evidence_code} is not a supported image format.")

    t0 = time.perf_counter()
    storage_backend = storage or get_storage_backend()
    raw_bytes = storage_backend.read_original(evidence.storage_key)

    with Image.open(io.BytesIO(raw_bytes)) as img:
        rgb = img.convert("RGB")
        hashes = compute_image_hashes(rgb)

        # Compression & quantization indicators
        quant_tables = len(getattr(img, "quantization", {}) or {})
        compression_indicators = {
            "original_format": img.format,
            "dimensions": f"{img.width}x{img.height}",
            "color_mode": img.mode,
            "jpeg_quantization_tables": quant_tables,
            "icc_profile_present": bool(img.info.get("icc_profile")),
            "exif_present": bool(img.getexif()) if hasattr(img, "getexif") else False,
        }

        # Error Level Analysis (ELA): re-save copy at controlled JPEG quality in memory
        recompressed_buf = io.BytesIO()
        rgb.save(recompressed_buf, format="JPEG", quality=ela_quality)
        recompressed_buf.seek(0)
        with Image.open(recompressed_buf) as recomp_img:
            diff = ImageChops.difference(rgb, recomp_img.convert("RGB"))
            arr = np.asarray(diff, dtype=np.float32)
            ela_stats = {
                "ela_quality": ela_quality,
                "ela_scale_factor": ela_scale,
                "mean_residual": round(float(arr.mean()), 4),
                "max_residual": round(float(arr.max()), 4),
                "std_residual": round(float(arr.std()), 4),
                "interpretation_notice": (
                    "ELA residual statistics are compression-difference indicators only; "
                    "they do NOT establish image authenticity or manipulation on their own."
                ),
            }
            extrema = diff.getextrema()
            max_diff = max(hi for _, hi in extrema) or 1
            scale = min(ela_scale, max(1, int(255.0 / max_diff)))
            ela_visual = ImageEnhance.Brightness(diff).enhance(scale)
            ela_out_buf = io.BytesIO()
            ela_visual.save(ela_out_buf, format="PNG")
            ela_bytes = ela_out_buf.getvalue()

    # Duplicate & perceptual similarity check across other images in the investigation (and system)
    other_images = db.scalars(
        select(Evidence).where(
            Evidence.id != evidence.id,
            Evidence.file_extension.in_([".png", ".jpg", ".jpeg"]),
        )
    ).all()
    duplicates: list[dict[str, Any]] = []
    visually_similar: list[dict[str, Any]] = []
    for other in other_images:
        if other.sha256_hash == evidence.sha256_hash:
            duplicates.append(
                {
                    "evidence_id": other.id,
                    "evidence_code": other.evidence_code,
                    "filename": other.original_filename,
                    "match_type": "EXACT_SHA256_DUPLICATE",
                }
            )
            continue
        other_phash = (other.file_metadata_json or {}).get("perceptual_hashes", {}).get("phash")
        if not other_phash and storage_backend.exists(other.storage_key):
            try:
                with Image.open(io.BytesIO(storage_backend.read_original(other.storage_key))) as o_img:
                    other_phash = compute_image_hashes(o_img)["phash"]
            except Exception:
                other_phash = None
        if other_phash:
            dist = hamming_distance_hex(hashes["phash"], other_phash)
            if dist <= 10:
                visually_similar.append(
                    {
                        "evidence_id": other.id,
                        "evidence_code": other.evidence_code,
                        "filename": other.original_filename,
                        "phash_hamming_distance": dist,
                        "similarity_ratio": round(max(0.0, 1.0 - dist / 64.0), 3),
                        "match_type": "PERCEPTUAL_SIMILARITY",
                    }
                )

    duration_ms = int((time.perf_counter() - t0) * 1000)

    # Update evidence metadata with perceptual hashes (never modifying original file)
    meta = dict(evidence.file_metadata_json or {})
    meta["perceptual_hashes"] = hashes
    meta["compression_indicators"] = compression_indicators
    evidence.file_metadata_json = meta

    job = _create_processing_job(
        db,
        evidence=evidence,
        job_type="IMAGE_FORENSIC_LENS",
        tool_name="ForensicLens-ImageAnalyzer",
        tool_version=FORENSICLENS_VERSION,
        duration_ms=duration_ms,
        summary_json={
            "perceptual_hashes": hashes,
            "ela_stats": ela_stats,
            "exact_duplicates": len(duplicates),
            "visually_similar": len(visually_similar),
        },
        actor=actor,
    )

    ela_artifact = _save_derived_artifact(
        db,
        storage=storage_backend,
        evidence=evidence,
        job=job,
        artifact_type="ELA_MAP",
        filename="ela_map.png",
        content=ela_bytes,
        mime_type="image/png",
        source_reference=f"image:{evidence.original_filename} (quality={ela_quality})",
        perceptual_hash=hashes["phash"],
        metadata_json={"ela_stats": ela_stats, "compression_indicators": compression_indicators},
    )

    if actor:
        append_custody_event(
            db,
            evidence=evidence,
            event_type="EXAMINED",
            actor=actor,
            notes=f"ForensicLens Image Examination ({job.job_code}) generated ELA map {ela_artifact.artifact_code} and perceptual hashes.",
        )

    db.flush()
    return {
        "job": job,
        "ela_artifact": ela_artifact,
        "perceptual_hashes": hashes,
        "compression_indicators": compression_indicators,
        "ela_stats": ela_stats,
        "exact_duplicates": duplicates,
        "visually_similar": visually_similar,
    }


def analyze_video_evidence(
    db: Session,
    *,
    evidence: Evidence,
    actor: Optional[User] = None,
    max_keyframes: int = 6,
    storage: Optional[StorageBackend] = None,
) -> dict[str, Any]:
    """Perform safe video examination: metadata, thumbnail, key-frame extraction, duplicate-frame & temporal checks."""
    if evidence.file_extension not in {".mp4", ".avi", ".mov"}:
        raise ValueError(f"Evidence {evidence.evidence_code} is not a supported video format.")

    t0 = time.perf_counter()
    storage_backend = storage or get_storage_backend()
    raw_bytes = storage_backend.read_original(evidence.storage_key)

    tmp_path = None
    extracted_frames: list[EvidenceDerivedArtifact] = []
    thumbnail_artifact: Optional[EvidenceDerivedArtifact] = None
    duplicate_frames: list[dict[str, Any]] = []
    frame_deltas: list[float] = []

    try:
        with tempfile.NamedTemporaryFile(suffix=evidence.file_extension, delete=False) as tf:
            tf.write(raw_bytes)
            tmp_path = tf.name

        cap = cv2.VideoCapture(tmp_path)
        if not cap.isOpened():
            raise ValueError("Unable to open video container safely with OpenCV.")

        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        fourcc_int = int(cap.get(cv2.CAP_PROP_FOURCC) or 0)
        codec = "".join(chr((fourcc_int >> 8 * i) & 0xFF) for i in range(4)).strip("\x00") or "unknown"
        duration_sec = round(total_frames / fps, 3) if fps > 0 and total_frames > 0 else 0.0

        video_meta = {
            "codec_fourcc": codec,
            "width_px": width,
            "height_px": height,
            "fps": round(fps, 3),
            "frame_count": total_frames,
            "duration_seconds": duration_sec,
            "temporal_notice": (
                "Key-frame extraction and temporal consistency metrics are observational indicators only; "
                "deepfake authenticity is not claimed."
            ),
        }

        if total_frames <= 0:
            # Count manually if container header lacks frame count
            sampled_indices = [0]
        else:
            step = max(1, total_frames // max_keyframes)
            sampled_indices = list(range(0, total_frames, step))[:max_keyframes]

        job = _create_processing_job(
            db,
            evidence=evidence,
            job_type="VIDEO_FORENSIC_LENS",
            tool_name="ForensicLens-VideoAnalyzer",
            tool_version=f"{FORENSICLENS_VERSION}/OpenCV-{cv2.__version__}",
            duration_ms=0,
            summary_json=video_meta,
            actor=actor,
        )

        prev_gray: Optional[np.ndarray] = None
        seen_hashes: list[tuple[int, str, str]] = []

        for idx, frame_idx in enumerate(sampled_indices):
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
            ok, frame_bgr = cap.read()
            if not ok or frame_bgr is None:
                continue

            frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
            pil_frame = Image.fromarray(frame_rgb)
            hashes = compute_image_hashes(pil_frame)
            timestamp_sec = round(frame_idx / fps, 3) if fps > 0 else float(idx)

            gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
            if prev_gray is not None and prev_gray.shape == gray.shape:
                delta = float(np.mean(np.abs(gray.astype(np.float32) - prev_gray.astype(np.float32))))
                frame_deltas.append(round(delta, 3))
            prev_gray = gray

            # Duplicate frame detection via pHash hamming distance
            for prev_idx, prev_code, prev_phash in seen_hashes:
                dist = hamming_distance_hex(hashes["phash"], prev_phash)
                if dist <= 3:
                    duplicate_frames.append(
                        {
                            "frame_index": frame_idx,
                            "matches_frame_index": prev_idx,
                            "matches_artifact_code": prev_code,
                            "phash_distance": dist,
                        }
                    )
                    break

            buf = io.BytesIO()
            pil_frame.save(buf, format="PNG")
            frame_bytes = buf.getvalue()

            if idx == 0:
                thumb_img = pil_frame.copy()
                thumb_img.thumbnail((320, 240))
                tbuf = io.BytesIO()
                thumb_img.save(tbuf, format="PNG")
                thumbnail_artifact = _save_derived_artifact(
                    db,
                    storage=storage_backend,
                    evidence=evidence,
                    job=job,
                    artifact_type="VIDEO_THUMBNAIL",
                    filename="thumbnail.png",
                    content=tbuf.getvalue(),
                    mime_type="image/png",
                    source_reference=f"video:{evidence.original_filename} frame=0 t=0.000s",
                    perceptual_hash=hashes["phash"],
                    metadata_json={"frame_index": 0, "timestamp_seconds": 0.0},
                )

            kf_art = _save_derived_artifact(
                db,
                storage=storage_backend,
                evidence=evidence,
                job=job,
                artifact_type="VIDEO_KEYFRAME",
                filename=f"frame_{frame_idx:05d}.png",
                content=frame_bytes,
                mime_type="image/png",
                source_reference=f"video:{evidence.original_filename} frame={frame_idx} t={timestamp_sec:.3f}s",
                perceptual_hash=hashes["phash"],
                metadata_json={
                    "frame_index": frame_idx,
                    "timestamp_seconds": timestamp_sec,
                    "perceptual_hashes": hashes,
                },
            )
            extracted_frames.append(kf_art)
            seen_hashes.append((frame_idx, kf_art.artifact_code, hashes["phash"]))

        cap.release()
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)

    duration_ms = int((time.perf_counter() - t0) * 1000)
    temporal_consistency = {
        "sampled_frame_count": len(extracted_frames),
        "duplicate_frame_pairs": len(duplicate_frames),
        "mean_interframe_delta": round(float(np.mean(frame_deltas)), 3) if frame_deltas else 0.0,
        "std_interframe_delta": round(float(np.std(frame_deltas)), 3) if frame_deltas else 0.0,
    }
    job.duration_ms = duration_ms
    job.summary_json = {**video_meta, "temporal_consistency": temporal_consistency}

    meta = dict(evidence.file_metadata_json or {})
    meta.update(video_meta)
    meta["temporal_consistency"] = temporal_consistency
    evidence.file_metadata_json = meta

    if actor:
        append_custody_event(
            db,
            evidence=evidence,
            event_type="EXAMINED",
            actor=actor,
            notes=f"ForensicLens Video Examination ({job.job_code}) extracted {len(extracted_frames)} keyframes.",
        )
    db.flush()

    return {
        "job": job,
        "video_metadata": video_meta,
        "temporal_consistency": temporal_consistency,
        "duplicate_frames": duplicate_frames,
        "thumbnail_artifact": thumbnail_artifact,
        "keyframe_artifacts": extracted_frames,
    }


def _run_ocr_on_image_bytes(img_bytes: bytes) -> tuple[str, str, str]:
    """Run offline OCR if tesseract or Windows OCR is available; never fabricate OCR text."""
    tesseract_bin = shutil.which("tesseract")
    if tesseract_bin:
        try:
            import pytesseract
            with Image.open(io.BytesIO(img_bytes)) as img:
                text = pytesseract.image_to_string(img)
            return text.strip(), "SUCCESS", "pytesseract"
        except Exception as exc:
            return "", "ERROR", f"pytesseract failed: {exc}"

    # Windows built-in WinRT OCR fallback via PowerShell if on Windows
    if os.name == "nt":
        tmp_img = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
                tf.write(img_bytes)
                tmp_img = tf.name
            ps_script = (
                "Add-Type -AssemblyName System.Runtime.WindowsRuntime; "
                "$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]; "
                "$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType=WindowsRuntime]; "
                "$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]; "
                "$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]; "
                "function Await($WinRtTask, $ResultType) { $netTask = $asTaskGeneric.MakeGenericMethod($ResultType).Invoke($null, @($WinRtTask)); $netTask.Wait(-1) | Out-Null; return $netTask.Result }; "
                f"$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync('{tmp_img}')) ([Windows.Storage.StorageFile]); "
                "$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream]); "
                "$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder]); "
                "$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap]); "
                "$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages(); "
                "if ($null -eq $engine) { Write-Output ''; exit 2 }; "
                "$res = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult]); "
                "Write-Output $res.Text"
            )
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                capture_output=True,
                text=True,
                timeout=12,
            )
            if proc.returncode == 0:
                return proc.stdout.strip(), "SUCCESS", "Windows.Media.Ocr"
        except Exception:
            pass
        finally:
            if tmp_img and os.path.exists(tmp_img):
                os.unlink(tmp_img)

    return "", "UNAVAILABLE", "No local OCR binary (tesseract) or WinRT OCR language pack available."


def extract_document_text_segments(
    *,
    filename: str,
    extension: str,
    content: bytes,
    run_ocr: bool = True,
) -> dict[str, Any]:
    """Extract text segments with exact page/source provenance and optional OCR for images/scanned PDFs."""
    segments: list[dict[str, Any]] = []
    ocr_details: list[dict[str, Any]] = []

    if extension == ".pdf":
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            for idx, page in enumerate(pdf.pages[:25], start=1):
                txt = (page.extract_text() or "").strip()
                if txt:
                    segments.append({"location": f"page={idx}", "text": txt, "method": "pdfplumber"})
                elif run_ocr:
                    # Render scanned page to PNG via pypdfium2 and run OCR
                    try:
                        doc = pdfium.PdfDocument(content)
                        pil_page = doc[idx - 1].render(scale=2.0).to_pil()
                        pbuf = io.BytesIO()
                        pil_page.save(pbuf, format="PNG")
                        ocr_txt, ocr_status, ocr_engine = _run_ocr_on_image_bytes(pbuf.getvalue())
                        ocr_details.append({"location": f"page={idx}", "status": ocr_status, "engine": ocr_engine})
                        if ocr_txt:
                            segments.append({"location": f"page={idx} (OCR)", "text": ocr_txt, "method": ocr_engine})
                    except Exception as exc:
                        ocr_details.append({"location": f"page={idx}", "status": "ERROR", "engine": str(exc)})

    elif extension in {".png", ".jpg", ".jpeg"}:
        if run_ocr:
            ocr_txt, ocr_status, ocr_engine = _run_ocr_on_image_bytes(content)
            ocr_details.append({"location": f"image:{filename}", "status": ocr_status, "engine": ocr_engine})
            if ocr_txt:
                segments.append({"location": f"image:{filename} (OCR)", "text": ocr_txt, "method": ocr_engine})

    elif extension in {".txt", ".csv", ".json"}:
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = content.decode("latin-1", errors="ignore")
        if extension == ".json":
            try:
                text = json.dumps(json.loads(text), indent=2)
            except Exception:
                pass
        segments.append({"location": f"file:{filename}", "text": text, "method": "utf8_text"})

    combined = "\n".join(s["text"] for s in segments)
    normalised = re.sub(r"\s+", " ", combined).strip().lower()
    return {
        "segments": segments,
        "combined_text": combined,
        "normalised_text": normalised,
        "ocr_details": ocr_details,
    }


def analyze_document_evidence(
    db: Session,
    *,
    evidence: Evidence,
    actor: Optional[User] = None,
    run_ocr: bool = True,
    storage: Optional[StorageBackend] = None,
) -> dict[str, Any]:
    """Run ForensicLens document & OCR examination plus duplicate/near-duplicate text detection."""
    t0 = time.perf_counter()
    storage_backend = storage or get_storage_backend()
    raw_bytes = storage_backend.read_original(evidence.storage_key)

    parsed = extract_document_text_segments(
        filename=evidence.original_filename,
        extension=evidence.file_extension,
        content=raw_bytes,
        run_ocr=run_ocr,
    )

    # Near-duplicate detection against other text/document/image evidence
    from difflib import SequenceMatcher
    other_docs = db.scalars(
        select(Evidence).where(
            Evidence.id != evidence.id,
            Evidence.file_extension.in_([".pdf", ".txt", ".csv", ".json"]),
        )
    ).all()
    duplicates: list[dict[str, Any]] = []
    norm_self = parsed["normalised_text"][:8000]
    for other in other_docs:
        if other.sha256_hash == evidence.sha256_hash:
            duplicates.append(
                {
                    "evidence_id": other.id,
                    "evidence_code": other.evidence_code,
                    "filename": other.original_filename,
                    "similarity": 1.0,
                    "match_type": "EXACT_SHA256_DUPLICATE",
                }
            )
            continue
        if norm_self and storage_backend.exists(other.storage_key):
            try:
                o_parsed = extract_document_text_segments(
                    filename=other.original_filename,
                    extension=other.file_extension,
                    content=storage_backend.read_original(other.storage_key),
                    run_ocr=False,
                )
                norm_other = o_parsed["normalised_text"][:8000]
                if norm_other:
                    ratio = SequenceMatcher(None, norm_self, norm_other).ratio()
                    if ratio >= 0.72:
                        duplicates.append(
                            {
                                "evidence_id": other.id,
                                "evidence_code": other.evidence_code,
                                "filename": other.original_filename,
                                "similarity": round(ratio, 3),
                                "match_type": "NEAR_DUPLICATE_TEXT",
                            }
                        )
            except Exception:
                continue

    duration_ms = int((time.perf_counter() - t0) * 1000)
    job = _create_processing_job(
        db,
        evidence=evidence,
        job_type="DOCUMENT_OCR_ANALYSIS",
        tool_name="ForensicLens-DocAnalyzer",
        tool_version=FORENSICLENS_VERSION,
        duration_ms=duration_ms,
        summary_json={
            "segment_count": len(parsed["segments"]),
            "character_count": len(parsed["combined_text"]),
            "ocr_details": parsed["ocr_details"],
            "duplicate_matches": len(duplicates),
        },
        actor=actor,
    )

    text_artifact = None
    if parsed["combined_text"]:
        text_artifact = _save_derived_artifact(
            db,
            storage=storage_backend,
            evidence=evidence,
            job=job,
            artifact_type="OCR_TEXT",
            filename="extracted_text.txt",
            content=parsed["combined_text"].encode("utf-8"),
            mime_type="text/plain",
            source_reference=f"document:{evidence.original_filename}",
            metadata_json={"segments_count": len(parsed["segments"]), "ocr_details": parsed["ocr_details"]},
        )

    db.flush()
    return {
        "job": job,
        "text_artifact": text_artifact,
        "segments": parsed["segments"],
        "combined_text": parsed["combined_text"],
        "normalised_text": parsed["normalised_text"],
        "ocr_details": parsed["ocr_details"],
        "duplicates": duplicates,
    }
