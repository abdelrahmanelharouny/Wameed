from __future__ import annotations

import io
import sqlite3
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from wameed.application.api import create_app
from wameed.application.service import InspectionService
from wameed.application.store import InspectionStore


REPO = Path(__file__).resolve().parents[1]
OPERATOR = "operator-secret-token-0123456789"
VIEWER = "viewer-secret-token-0123456789"
ADMIN = "admin-secret-token-0123456789"


def _image_bytes(size=(300, 300)) -> bytes:
    image = Image.new("L", size, 120)
    draw = ImageDraw.Draw(image)
    for x in range(15, size[0], 32):
        draw.line((x, 0, x, size[1]), fill=210, width=2)
    for y in range(18, size[1], 80):
        draw.line((0, y, size[0], y), fill=235, width=3)
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def test_store_persists_records_and_hash_chained_audit(tmp_path):
    store = InspectionStore(tmp_path)
    inspection_id = "inspection-0001"
    store.create_inspection(
        inspection_id=inspection_id,
        source_filename="cell.png",
        source_path="images/inspection-0001.png",
        source_sha256="a" * 64,
        config_id="elpv",
        actor="operator",
        role="operator",
    )
    store.update_inspection(
        inspection_id, status="PROCESSING", actor="operator", role="operator"
    )
    store.update_inspection(
        inspection_id, status="COMPLETE", actor="operator", role="operator",
        report={"status": "complete", "quality": {"status": "PASS"}},
    )
    record = store.get_inspection(inspection_id)
    assert record["status"] == "COMPLETE"
    assert record["report"]["quality"]["status"] == "PASS"
    events = store.list_events(inspection_id)
    assert [item["event_type"] for item in events] == [
        "INSPECTION_RECEIVED", "INSPECTION_PROCESSING", "INSPECTION_COMPLETE"
    ]
    assert store.verify_audit_chain()["valid"] is True


def test_audit_chain_detects_event_tampering(tmp_path):
    store = InspectionStore(tmp_path)
    store.create_inspection(
        inspection_id="inspection-0002",
        source_filename="cell.png",
        source_path="images/inspection-0002.png",
        source_sha256="b" * 64,
        config_id="elpv",
        actor="operator",
        role="operator",
    )
    with sqlite3.connect(store.database_path) as db:
        db.execute(
            "UPDATE audit_events SET details_json=? WHERE sequence=1",
            ('{"tampered":true}',),
        )
    result = store.verify_audit_chain()
    assert result["valid"] is False
    assert result["reason"] == "event_hash_mismatch"


def test_service_persists_original_then_runs_imaging_pipeline(tmp_path):
    store = InspectionStore(tmp_path / "store")
    service = InspectionService(
        store, config_root=REPO / "configs" / "imaging", max_upload_bytes=2_000_000
    )
    source = _image_bytes()
    inspection_id = service.receive_upload(
        filename="solar-cell.png", content=source, config_id="elpv",
        actor="test-operator", role="operator",
    )
    image_path = store.image_path(inspection_id)
    assert image_path.read_bytes() == source
    result = service.process(inspection_id, actor="test-operator", role="operator")
    assert result["status"] in {"COMPLETE", "PARTIAL"}
    assert result["report"] is not None
    assert result["report"]["report_schema_version"] == "phase4.1.1"
    assert store.verify_audit_chain()["valid"] is True


def test_service_rejects_unsafe_or_oversized_upload(tmp_path):
    store = InspectionStore(tmp_path / "store")
    service = InspectionService(
        store, config_root=REPO / "configs" / "imaging", max_upload_bytes=1024
    )
    with pytest.raises(ValueError, match="exceeds"):
        service.receive_upload(
            filename="cell.png", content=b"x" * 1025, config_id="elpv",
            actor="operator", role="operator",
        )
    with pytest.raises(ValueError, match="unsupported image extension"):
        service.receive_upload(
            filename="cell.exe", content=b"image", config_id="elpv",
            actor="operator", role="operator",
        )
    with pytest.raises(ValueError, match="unknown imaging config"):
        service.receive_upload(
            filename="cell.png", content=b"image", config_id="../outside",
            actor="operator", role="operator",
        )


def test_api_authentication_dashboard_upload_artifacts_and_exports(tmp_path):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    app = create_app(
        storage_dir=tmp_path / "data",
        config_root=REPO / "configs" / "imaging",
        tokens={VIEWER: "viewer", OPERATOR: "operator", ADMIN: "admin"},
        max_upload_bytes=2_000_000,
    )
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/dashboard").status_code == 200
    assert "Inspection workspace" in client.get("/dashboard").text
    assert client.get("/dashboard/assets/app.js").status_code == 200
    assert client.get("/api/v1/inspections").status_code == 401
    assert client.get(
        "/api/v1/inspections", headers={"Authorization": f"Bearer {VIEWER}"}
    ).status_code == 200

    forbidden = client.post(
        "/api/v1/inspections",
        headers={"Authorization": f"Bearer {VIEWER}"},
        files={"image": ("cell.png", _image_bytes(), "image/png")},
        data={"config_id": "elpv"},
    )
    assert forbidden.status_code == 403

    response = client.post(
        "/api/v1/inspections",
        headers={"Authorization": f"Bearer {OPERATOR}"},
        files={"image": ("cell.png", _image_bytes(), "image/png")},
        data={"config_id": "elpv"},
    )
    assert response.status_code == 202
    inspection_id = response.json()["inspection_id"]
    viewer_headers = {"Authorization": f"Bearer {VIEWER}"}
    detail = client.get(f"/api/v1/inspections/{inspection_id}", headers=viewer_headers)
    assert detail.status_code == 200
    record = detail.json()
    assert record["status"] in {"COMPLETE", "PARTIAL"}
    assert "source_path" not in record
    assert "native_path" not in record["report"]["provenance"]

    json_response = client.get(
        f"/api/v1/inspections/{inspection_id}/report.json", headers=viewer_headers
    )
    csv_response = client.get(
        f"/api/v1/inspections/{inspection_id}/report.csv", headers=viewer_headers
    )
    pdf_response = client.get(
        f"/api/v1/inspections/{inspection_id}/report.pdf", headers=viewer_headers
    )
    assert json_response.status_code == 200
    assert csv_response.status_code == 200 and "text/csv" in csv_response.headers["content-type"]
    assert pdf_response.status_code == 200 and pdf_response.content.startswith(b"%PDF")

    attachment = client.post(
        f"/api/v1/inspections/{inspection_id}/artifacts",
        headers={"Authorization": f"Bearer {OPERATOR}"},
        data={"kind": "overlay"},
        files={"file": ("overlay.png", _image_bytes((32, 32)), "image/png")},
    )
    assert attachment.status_code == 201
    artifact_id = attachment.json()["artifact_id"]
    artifact = client.get(
        f"/api/v1/inspections/{inspection_id}/artifacts/{artifact_id}",
        headers=viewer_headers,
    )
    assert artifact.status_code == 200
    assert artifact.content.startswith(b"\x89PNG")

    audit_forbidden = client.get("/api/v1/audit/verify", headers=viewer_headers)
    audit_allowed = client.get(
        "/api/v1/audit/verify", headers={"Authorization": "Bearer " + ADMIN}
    )
    assert audit_forbidden.status_code == 403
    assert audit_allowed.status_code == 200
    assert audit_allowed.json()["valid"] is True

    with client.websocket_connect(f"/ws/inspections/{inspection_id}") as websocket:
        websocket.send_json({"token": VIEWER})
        first_event = websocket.receive_json()
        assert first_event["event_type"] == "INSPECTION_RECEIVED"


def test_api_me_and_system_gates_endpoints(tmp_path):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    app = create_app(
        storage_dir=tmp_path / "data",
        config_root=REPO / "configs" / "imaging",
        tokens={VIEWER: "viewer", OPERATOR: "operator", ADMIN: "admin"},
        max_upload_bytes=2_000_000,
    )
    client = TestClient(app)

    assert client.get("/api/v1/me").status_code == 401
    assert client.get("/api/v1/system/gates").status_code == 401

    viewer_me = client.get("/api/v1/me", headers={"Authorization": f"Bearer {VIEWER}"})
    assert viewer_me.status_code == 200
    assert viewer_me.json() == {
        "actor": "api:viewer",
        "role": "viewer",
        "permissions": {
            "can_view": True,
            "can_upload": False,
            "can_attach_artifacts": False,
            "can_verify_audit": False,
        },
    }

    operator_me = client.get("/api/v1/me", headers={"Authorization": f"Bearer {OPERATOR}"})
    assert operator_me.status_code == 200
    assert operator_me.json()["permissions"]["can_upload"] is True
    assert operator_me.json()["permissions"]["can_attach_artifacts"] is True
    assert operator_me.json()["permissions"]["can_verify_audit"] is False

    admin_me = client.get("/api/v1/me", headers={"Authorization": f"Bearer {ADMIN}"})
    assert admin_me.status_code == 200
    assert admin_me.json()["permissions"]["can_verify_audit"] is True

    gates_response = client.get(
        "/api/v1/system/gates", headers={"Authorization": f"Bearer {VIEWER}"}
    )
    assert gates_response.status_code == 200
    body = gates_response.json()
    assert body["phase_count"] == 17
    assert [p["id"] for p in body["phases"]] == list(range(17))
    assert body["pilot_gate"]["status"] in {"BLOCKED", "UNAVAILABLE"}
    assert body["release_gate"]["status"] in {"BLOCKED", "UNAVAILABLE"}
    assert str(REPO) not in gates_response.text
    assert REPO.as_posix() not in gates_response.text
    assert "active_checkpoint" in body["inference"]
