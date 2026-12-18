import hashlib
import io
import json

from PIL import Image
from reportlab.pdfgen import canvas

from tests.conftest import auth_headers


def _make_pdf_bytes() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.setTitle("Test Forensic PDF")
    c.setAuthor("Test Author")
    c.drawString(72, 720, "Synthetic test indicator 203.0.113.77 and admin@test.example")
    c.showPage()
    c.save()
    return buf.getvalue()


def _make_png_bytes() -> bytes:
    img = Image.new("RGB", (120, 80), color=(30, 40, 50))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_file_validation_rejects_malicious_or_invalid_payloads(client):
    inv_hdrs = auth_headers(client, "investigator", "Investigator!2026")
    case = client.post(
        "/api/investigations",
        json={"title": "Forensic Validation Case", "description": "Test file validation"},
        headers=inv_hdrs,
    ).json()
    case_id = case["id"]

    # Disallowed extension (.exe)
    bad_ext = client.post(
        "/api/evidence",
        data={
            "investigation_id": str(case_id),
            "category": "Other",
            "description": "Disallowed executable",
            "source_info": "Test",
        },
        files={"file": ("payload.exe", b"MZ\x90\x00test", "application/octet-stream")},
        headers=inv_hdrs,
    )
    assert bad_ext.status_code == 400

    # MZ executable disguised as .txt
    spoof_txt = client.post(
        "/api/evidence",
        data={
            "investigation_id": str(case_id),
            "category": "Log / Text",
            "description": "Spoofed executable",
            "source_info": "Test",
        },
        files={"file": ("notes.txt", b"MZ\x90\x00binary", "text/plain")},
        headers=inv_hdrs,
    )
    assert spoof_txt.status_code == 400

    # Invalid PNG signature
    bad_png = client.post(
        "/api/evidence",
        data={
            "investigation_id": str(case_id),
            "category": "Image",
            "description": "Fake PNG",
            "source_info": "Test",
        },
        files={"file": ("fake.png", b"NOT_A_PNG_HEADER", "image/png")},
        headers=inv_hdrs,
    )
    assert bad_png.status_code == 400

    # Empty file rejected
    empty_txt = client.post(
        "/api/evidence",
        data={
            "investigation_id": str(case_id),
            "category": "Log / Text",
            "description": "Empty file",
            "source_info": "Test",
        },
        files={"file": ("empty.txt", b"", "text/plain")},
        headers=inv_hdrs,
    )
    assert empty_txt.status_code == 400

    # Malformed JSON rejected
    bad_json = client.post(
        "/api/evidence",
        data={
            "investigation_id": str(case_id),
            "category": "Structured Data",
            "description": "Malformed JSON",
            "source_info": "Test",
        },
        files={"file": ("bad.json", b"{not valid json", "application/json")},
        headers=inv_hdrs,
    )
    assert bad_json.status_code == 400


def test_evidence_upload_sha256_examination_and_custody_flow(client, test_env):
    inv_hdrs = auth_headers(client, "investigator", "Investigator!2026")
    analyst_hdrs = auth_headers(client, "analyst", "Analyst!2026")
    case = client.post(
        "/api/investigations",
        json={"title": "Forensic Custody Case", "description": "Test SHA-256 and custody"},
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

    pdf_bytes = _make_pdf_bytes()
    expected_sha = hashlib.sha256(pdf_bytes).hexdigest()

    # Upload PDF
    up_pdf = client.post(
        "/api/evidence",
        data={
            "investigation_id": str(case_id),
            "category": "Document",
            "description": "Unit test PDF artifact",
            "source_info": "Synthetic Unit Harness",
        },
        files={"file": ("unit_test_doc.pdf", pdf_bytes, "application/pdf")},
        headers=inv_hdrs,
    )
    assert up_pdf.status_code == 201
    ev = up_pdf.json()
    assert ev["sha256_hash"] == expected_sha
    assert ev["integrity_status"] == "Verified"
    assert ev["file_metadata_json"]["page_count"] == 1
    assert len(ev["custody_events"]) >= 1
    assert ev["custody_events"][0]["event_type"] == "REGISTERED"

    # Upload PNG and JSON too
    png_bytes = _make_png_bytes()
    up_png = client.post(
        "/api/evidence",
        data={
            "investigation_id": str(case_id),
            "category": "Image",
            "description": "Unit test PNG",
            "source_info": "Test Harness",
        },
        files={"file": ("capture.png", png_bytes, "image/png")},
        headers=inv_hdrs,
    )
    assert up_png.status_code == 201
    assert up_png.json()["file_metadata_json"]["width_px"] == 120

    json_bytes = json.dumps({"event": "test", "ip": "198.51.100.5"}).encode("utf-8")
    up_json = client.post(
        "/api/evidence",
        data={
            "investigation_id": str(case_id),
            "category": "Structured Data",
            "description": "Unit test JSON",
            "source_info": "Test Harness",
        },
        files={"file": ("alert.json", json_bytes, "application/json")},
        headers=inv_hdrs,
    )
    assert up_json.status_code == 201
    assert "event" in up_json.json()["file_metadata_json"]["top_level_keys"]

    # Verify integrity endpoint
    ver = client.post(f"/api/evidence/{ev['id']}/verify-integrity", headers=analyst_hdrs)
    assert ver.status_code == 200
    assert ver.json()["verification_status"] == "MATCH"

    # Run forensic examination
    exam = client.post(
        f"/api/forensics/evidence/{ev['id']}/examine",
        json={
            "status": "Completed",
            "examiner_observations": "Confirmed PDF text contains test IP 203.0.113.77.",
            "summary": "Safe static PDF inspection complete.",
        },
        headers=analyst_hdrs,
    )
    assert exam.status_code == 200
    ex_data = exam.json()
    assert ex_data["integrity_verified"] is True
    assert "203.0.113.77" in ex_data["automated_indicators"]["ipv4_addresses"]

    # Transfer custody to analyst
    directory = client.get("/api/users/directory", headers=inv_hdrs).json()
    analyst_id = next(u["id"] for u in directory if u["username"] == "analyst")
    transfer = client.post(
        f"/api/chain-of-custody/evidence/{ev['id']}/transfer",
        json={"to_user_id": analyst_id, "notes": "Transferring to analyst for secondary review."},
        headers=inv_hdrs,
    )
    assert transfer.status_code == 201
    assert transfer.json()["event_type"] == "TRANSFERRED"

    # Download original preserves exact bytes
    dl = client.get(f"/api/evidence/{ev['id']}/download", headers=analyst_hdrs)
    assert dl.status_code == 200
    assert dl.content == pdf_bytes

    # Tamper simulation on isolated test storage verifies MISMATCH detection
    import os
    import stat
    stored_files = list((test_env["storage_dir"] / "evidence_originals" / ev["evidence_code"]).glob("*"))
    assert len(stored_files) == 1
    target_path = stored_files[0]
    os.chmod(target_path, stat.S_IWRITE | stat.S_IREAD)
    target_path.write_bytes(b"TAMPERED_CONTENT")
    tamper_check = client.post(f"/api/evidence/{ev['id']}/verify-integrity", headers=analyst_hdrs)
    assert tamper_check.status_code == 200
    assert tamper_check.json()["verification_status"] == "MISMATCH"
    assert tamper_check.json()["integrity_status"] == "Mismatch"

    # Upload JPEG with EXIF Make tag and verify safe extraction + global search
    jpg_img = Image.new("RGB", (64, 48), color=(80, 90, 100))
    exif = jpg_img.getexif()
    exif[271] = "SyntheticCamCorp"  # Make
    jpg_buf = io.BytesIO()
    jpg_img.save(jpg_buf, format="JPEG", exif=exif)
    up_jpg = client.post(
        "/api/evidence",
        data={
            "investigation_id": str(case_id),
            "category": "Image",
            "description": "Synthetic JPEG EXIF artifact",
            "source_info": "Test Camera Fixture",
        },
        files={"file": ("exif_sample.jpg", jpg_buf.getvalue(), "image/jpeg")},
        headers=inv_hdrs,
    )
    assert up_jpg.status_code == 201
    assert up_jpg.json()["file_metadata_json"]["exif_tags"]["Make"] == "SyntheticCamCorp"

    search_res = client.get("/api/dashboard/search?q=exif_sample", headers=inv_hdrs)
    assert search_res.status_code == 200
    assert any(h["code"] == up_jpg.json()["evidence_code"] for h in search_res.json())
