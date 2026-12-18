import io
import os
import tempfile

import cv2
import numpy as np
from PIL import Image, ImageDraw

from tests.conftest import auth_headers


def _make_synthetic_jpeg(text_tint: int = 40) -> bytes:
    img = Image.new("RGB", (160, 120), color=(20, 30, text_tint))
    draw = ImageDraw.Draw(img)
    draw.rectangle([15, 15, 145, 105], outline=(200, 220, 240), width=3)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


def _make_synthetic_mp4() -> bytes:
    tmp = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False)
    tmp.close()
    try:
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(tmp.name, fourcc, 5.0, (128, 96))
        for i in range(10):
            frame = np.zeros((96, 128, 3), dtype=np.uint8)
            # First 3 frames identical to test duplicate-frame detection, then moving rectangle
            pos = 10 if i < 3 else 10 + i * 6
            cv2.rectangle(frame, (pos, 20), (pos + 24, 64), (56, 189, 248), -1)
            writer.write(frame)
        writer.release()
        with open(tmp.name, "rb") as f:
            return f.read()
    finally:
        if os.path.exists(tmp.name):
            os.unlink(tmp.name)


def test_forensiclens_image_ela_video_keyframes_and_doc_ocr(client):
    inv_hdrs = auth_headers(client, "investigator", "Investigator!2026")
    analyst_hdrs = auth_headers(client, "analyst", "Analyst!2026")

    case = client.post(
        "/api/investigations",
        json={
            "title": "[SYNTHETIC] ForensicLens Multimodal Case",
            "description": "Tests image ELA, video keyframes, document OCR/near-duplicates, and provenance.",
            "priority": "HIGH",
            "status": "Active",
            "is_synthetic": True,
        },
        headers=inv_hdrs,
    ).json()
    case_id = case["id"]
    directory = client.get("/api/users/directory", headers=inv_hdrs).json()
    analyst_id = next(u["id"] for u in directory if u["username"] == "analyst")
    client.post(
        f"/api/investigations/{case_id}/assignments",
        json={"user_id": analyst_id, "assignment_role": "Forensic Analyst"},
        headers=inv_hdrs,
    )

    # 1. Image upload + ELA + pHash + derived artifact download
    jpg_bytes = _make_synthetic_jpeg(45)
    ev_img = client.post(
        "/api/evidence",
        data={
            "investigation_id": str(case_id),
            "category": "Image",
            "description": "Synthetic JPEG for ELA",
            "source_info": "Unit Test",
        },
        files={"file": ("lens_test.jpg", jpg_bytes, "image/jpeg")},
        headers=inv_hdrs,
    )
    assert ev_img.status_code == 201
    img_id = ev_img.json()["id"]

    ela_res = client.post(f"/api/forensics/images/{img_id}/analyze", headers=analyst_hdrs)
    assert ela_res.status_code == 200
    ela_data = ela_res.json()
    assert "phash" in ela_data["perceptual_hashes"]
    assert ela_data["ela_artifact"]["artifact_type"] == "ELA_MAP"
    assert "indicators only" in ela_data["ela_stats"]["interpretation_notice"].lower()

    art_dl = client.get(
        f"/api/forensics/artifacts/{ela_data['ela_artifact']['id']}/download",
        headers=analyst_hdrs,
    )
    assert art_dl.status_code == 200
    assert art_dl.content.startswith(b"\x89PNG")

    # 2. Video upload + metadata + keyframe extraction + duplicate-frame check
    mp4_bytes = _make_synthetic_mp4()
    ev_vid = client.post(
        "/api/evidence",
        data={
            "investigation_id": str(case_id),
            "category": "Video",
            "description": "Synthetic MP4 for keyframe extraction",
            "source_info": "Unit Test",
        },
        files={"file": ("lens_video.mp4", mp4_bytes, "video/mp4")},
        headers=inv_hdrs,
    )
    assert ev_vid.status_code == 201
    vid_id = ev_vid.json()["id"]

    vid_res = client.post(f"/api/forensics/videos/{vid_id}/analyze?max_keyframes=5", headers=analyst_hdrs)
    assert vid_res.status_code == 200
    vid_data = vid_res.json()
    assert vid_data["video_metadata"]["width_px"] == 128
    assert vid_data["video_metadata"]["height_px"] == 96
    assert len(vid_data["keyframe_artifacts"]) >= 3
    assert vid_data["thumbnail_artifact"] is not None

    # 3. Document near-duplicate detection
    txt1 = b"Invoice INV-9001 from Apex Logistics Clearing Ltd. in Bangalore dated 2026-11-28 via 203.0.113.45"
    txt2 = b"Invoice INV-9001 from Apex Logistics Clearing Ltd. in Bangalore dated 2026-11-28 via 203.0.113.45 (copy)"
    ev_d1 = client.post(
        "/api/evidence",
        data={"investigation_id": str(case_id), "category": "Log / Text", "description": "Doc 1", "source_info": "Test"},
        files={"file": ("doc1.txt", txt1, "text/plain")},
        headers=inv_hdrs,
    ).json()
    ev_d2 = client.post(
        "/api/evidence",
        data={"investigation_id": str(case_id), "category": "Log / Text", "description": "Doc 2", "source_info": "Test"},
        files={"file": ("doc2.txt", txt2, "text/plain")},
        headers=inv_hdrs,
    ).json()

    doc_res = client.post(f"/api/forensics/documents/{ev_d2['id']}/analyze", headers=analyst_hdrs)
    assert doc_res.status_code == 200
    assert any(d["evidence_id"] == ev_d1["id"] for d in doc_res.json()["duplicates"])

    # 4. Provenance endpoint
    prov = client.get(f"/api/forensics/evidence/{vid_id}/provenance", headers=analyst_hdrs)
    assert prov.status_code == 200
    assert len(prov.json()["processing_jobs"]) >= 1
    assert len(prov.json()["derived_artifacts"]) >= 4


def test_toi_intelligence_entities_correlation_graph_timeline_reviews_snapshots_and_eval(client):
    inv_hdrs = auth_headers(client, "investigator", "Investigator!2026")
    analyst_hdrs = auth_headers(client, "analyst", "Analyst!2026")
    viewer_hdrs = auth_headers(client, "viewer", "Viewer!2026")

    case = client.post(
        "/api/investigations",
        json={
            "title": "[SYNTHETIC] TOI Intelligence Correlation Case",
            "description": "Verifies Bangalore->Bengaluru normalisation, multimodal leads, graph, timeline, and reviews.",
            "priority": "CRITICAL",
            "status": "Active",
            "is_synthetic": True,
        },
        headers=inv_hdrs,
    ).json()
    case_id = case["id"]
    directory = client.get("/api/users/directory", headers=inv_hdrs).json()
    analyst_id = next(u["id"] for u in directory if u["username"] == "analyst")
    client.post(
        f"/api/investigations/{case_id}/assignments",
        json={"user_id": analyst_id, "assignment_role": "Forensic Analyst"},
        headers=inv_hdrs,
    )

    # Evidence mentioning Bangalore and INV-7721 on 2026-11-28
    ev = client.post(
        "/api/evidence",
        data={"investigation_id": str(case_id), "category": "Log / Text", "description": "Log A", "source_info": "Test"},
        files={
            "file": (
                "case_log.txt",
                b"2026-11-28T10:00:00Z Reference INV-7721 at Bangalore office via meridian-pay-billing.example",
                "text/plain",
            )
        },
        headers=inv_hdrs,
    ).json()

    # Manual OSINT finding mentioning Bengaluru (normalised match!) and INV-7721 on Nov 2026 (uncertain date)
    fnd = client.post(
        "/api/osint/findings/manual",
        json={
            "investigation_id": case_id,
            "source_name": "Public Corporate Filing",
            "source_url": "https://registry-demo.toi.example/inv-7721",
            "title": "Public Filing for INV-7721 in Bengaluru",
            "retrieved_info": "Filing in Nov 2026 links INV-7721 at Bengaluru hub with domain meridian-pay-billing.example.",
        },
        headers=inv_hdrs,
    ).json()

    # Extract & normalise entities
    ext_res = client.post(f"/api/intelligence/entities/extract/{case_id}", headers=analyst_hdrs)
    assert ext_res.status_code == 200
    ents = ext_res.json()["entities"]
    assert any(
        e["entity_type"] == "LOCATION" and e["normalised_value"] == "Bengaluru"
        for e in ents
    )
    assert any(e["entity_type"] == "DATE" and e["is_uncertain_date"] is True for e in ents)

    # Run multimodal correlation
    corr_res = client.post(f"/api/intelligence/matching/{case_id}", headers=analyst_hdrs)
    assert corr_res.status_code == 200
    rels = corr_res.json()["relationships"]
    assert len(rels) >= 1
    rel = rels[0]
    assert rel["similarity_score"] > 0.2
    assert len(rel["signals"]) >= 1
    assert rel["review_status"] == "Unresolved"

    # Relationship Graph (NetworkX)
    gph = client.get(f"/api/intelligence/graph/{case_id}", headers=analyst_hdrs)
    assert gph.status_code == 200
    assert gph.json()["stats"]["node_count"] >= 4
    assert any(e.get("relationship_id") == rel["id"] for e in gph.json()["edges"])

    # Chronological Intelligence Timeline
    tl = client.get(f"/api/intelligence/timeline/{case_id}", headers=analyst_hdrs)
    assert tl.status_code == 200
    date_kinds = {item["date_kind"] for item in tl.json()}
    assert "COLLECTION_TIMESTAMP" in date_kinds
    assert "EXTRACTED_EVENT_DATE" in date_kinds

    # Human Review Decision (Viewer must be blocked with 403)
    denied_rev = client.post(
        f"/api/intelligence/reviews/{rel['id']}",
        json={"decision": "Confirmed for investigative relevance"},
        headers=viewer_hdrs,
    )
    assert denied_rev.status_code == 403

    ok_rev = client.post(
        f"/api/intelligence/reviews/{rel['id']}",
        json={
            "decision": "Confirmed for investigative relevance",
            "remarks": "Shared INV-7721, domain, and normalised Bengaluru location.",
            "contradiction_reviewed": True,
        },
        headers=analyst_hdrs,
    )
    assert ok_rev.status_code == 200
    assert ok_rev.json()["review_status"] == "Confirmed for investigative relevance"

    # OSINT Snapshot duplicate detection
    snap1 = client.post(
        "/api/osint/snapshots",
        json={
            "investigation_id": case_id,
            "source_url": "https://osint-demo.toi.example/notice-1",
            "manual_title": "Public Notice 1",
            "manual_text": "Official notice referencing INV-7721 and meridian-pay-billing.example.",
        },
        headers=inv_hdrs,
    )
    assert snap1.status_code == 201
    snap2 = client.post(
        "/api/osint/snapshots",
        json={
            "investigation_id": case_id,
            "source_url": "https://osint-demo.toi.example/notice-1-mirror",
            "manual_title": "Public Notice 1 Mirror",
            "manual_text": "Official notice referencing INV-7721 and meridian-pay-billing.example.",
        },
        headers=inv_hdrs,
    )
    assert snap2.status_code == 201
    assert snap2.json()["is_duplicate_of_id"] == snap1.json()["id"]

    # Advanced Report includes extracted entities & candidate relationships
    csv_rpt = client.post(
        "/api/reports",
        json={"investigation_id": case_id, "format": "CSV", "include_unverified": True},
        headers=inv_hdrs,
    ).json()
    csv_dl = client.get(f"/api/reports/{csv_rpt['id']}/download", headers=inv_hdrs)
    assert "EXTRACTED_ENTITY" in csv_dl.text
    assert "CANDIDATE_RELATIONSHIP" in csv_dl.text
    assert "HUMAN_REVIEW_DECISION" in csv_dl.text

    # Research Evaluation Framework benchmark execution
    eval_res = client.post("/api/evaluation/run", headers=analyst_hdrs)
    assert eval_res.status_code == 201
    eval_data = eval_res.json()
    metric_names = {m["metric_name"] for m in eval_data["metrics"]}
    assert "relationship_f1_score" in metric_names
    assert "visual_similarity_precision" in metric_names
    assert "duplicate_detection_rate" in metric_names
