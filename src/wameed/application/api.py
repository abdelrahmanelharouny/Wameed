"""Authenticated FastAPI application for inspection intake and reporting.

No anonymous write endpoints are exposed. Pass a token-to-role mapping or define
WAMEED_API_TOKENS as a JSON object, for example:
{"viewer-token":"viewer","operator-token":"operator","admin-token":"admin"}.
Tokens are never persisted or logged.
"""
import asyncio
import csv
import io
import json
import os
import secrets
from pathlib import Path
from typing import Mapping

from .service import InspectionService
from .store import InspectionNotFound, InspectionStore

_ROLE_LEVEL = {"viewer": 1, "operator": 2, "admin": 3}


def _load_tokens(tokens: Mapping[str, str] | None) -> dict[str, str]:
    if tokens is None:
        raw = os.environ.get("WAMEED_API_TOKENS", "")
        if not raw:
            raise ValueError(
                "API authentication is required; pass tokens or set WAMEED_API_TOKENS"
            )
        try:
            tokens = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError("WAMEED_API_TOKENS must be a JSON token-to-role object") from exc
    if not isinstance(tokens, Mapping) or not tokens:
        raise ValueError("at least one API token is required")
    result = {}
    for token, role in tokens.items():
        if not isinstance(token, str) or len(token) < 16:
            raise ValueError("API tokens must be strings with at least 16 characters")
        if role not in _ROLE_LEVEL:
            raise ValueError(f"unsupported API role: {role}")
        result[token] = role
    return result


def create_app(
    *,
    storage_dir: str | Path,
    config_root: str | Path,
    tokens: Mapping[str, str] | None = None,
    max_upload_bytes: int = 20 * 1024 * 1024,
):
    """Build the app lazily so the core Wameed package has no FastAPI dependency."""
    try:
        from fastapi import (
            BackgroundTasks, Depends, FastAPI, File, Form, Header,
            HTTPException, UploadFile, WebSocket, WebSocketDisconnect,
        )
        from fastapi.responses import FileResponse, JSONResponse, Response
        from fastapi.staticfiles import StaticFiles
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise ImportError("install the application extra: pip install -e '.[application]'") from exc

    configured_tokens = _load_tokens(tokens)
    store = InspectionStore(storage_dir)
    service = InspectionService(
        store, config_root=config_root, max_upload_bytes=max_upload_bytes
    )
    app = FastAPI(
        title="Wameed Inspection API",
        version="0.1.0",
        description="Traceable EL image inspection and evidence reporting.",
    )
    app.state.store = store
    app.state.service = service
    dashboard_dir = Path(os.environ.get("WAMEED_DASHBOARD_DIR", Path(__file__).resolve().parents[3] / "web" / "dashboard")).expanduser().resolve()
    if dashboard_dir.is_dir():
        app.mount("/dashboard/assets", StaticFiles(directory=dashboard_dir), name="dashboard-assets")

        @app.get("/dashboard", include_in_schema=False)
        def dashboard():
            return FileResponse(dashboard_dir / "index.html")

    def current_identity(authorization: str | None = Header(default=None)) -> dict:
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="Bearer token required")
        candidate = authorization[7:].strip()
        matched_role = None
        for known_token, role in configured_tokens.items():
            if secrets.compare_digest(candidate, known_token):
                matched_role = role
        if matched_role is None:
            raise HTTPException(status_code=401, detail="Invalid credentials")
        return {"actor": f"api:{matched_role}", "role": matched_role}

    def require_role(required: str):
        def dependency(identity: dict = Depends(current_identity)) -> dict:
            if _ROLE_LEVEL[identity["role"]] < _ROLE_LEVEL[required]:
                raise HTTPException(status_code=403, detail=f"{required} role required")
            return identity
        return dependency

    @app.exception_handler(InspectionNotFound)
    async def not_found_handler(request, exc):
        return JSONResponse(status_code=404, content={"detail": "inspection or artifact not found"})

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "wameed-inspection-api", "api_version": "v1"}

    @app.get("/api/v1/configs")
    def list_configs(identity: dict = Depends(require_role("viewer"))):
        return {"configs": service.available_configs}

    @app.get("/api/v1/inspections")
    def list_inspections(
        limit: int = 50,
        offset: int = 0,
        identity: dict = Depends(require_role("viewer")),
    ):
        try:
            return {"items": store.list_inspections(limit=limit, offset=offset)}
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/v1/inspections", status_code=202)
    async def submit_inspection(
        background_tasks: BackgroundTasks,
        image: UploadFile = File(...),
        config_id: str = Form("elpv"),
        identity: dict = Depends(require_role("operator")),
    ):
        content = await image.read(max_upload_bytes + 1)
        if len(content) > max_upload_bytes:
            raise HTTPException(status_code=413, detail="upload exceeds configured size limit")
        try:
            inspection_id = service.receive_upload(
                filename=image.filename or "upload.png",
                content=content,
                config_id=config_id,
                actor=identity["actor"],
                role=identity["role"],
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        background_tasks.add_task(
            service.process, inspection_id, actor=identity["actor"], role=identity["role"]
        )
        return {"inspection_id": inspection_id, "status": "RECEIVED"}

    def _public_record(record: dict) -> dict:
        result = dict(record)
        result.pop("source_path", None)
        def redact(value):
            if isinstance(value, dict):
                return {key: redact(item) for key, item in value.items()
                        if key not in {"native_path", "local_path", "source_path"}}
            if isinstance(value, list):
                return [redact(item) for item in value]
            return value
        if result.get("report") is not None:
            result["report"] = redact(result["report"])
        return result
    @app.get("/api/v1/inspections/{inspection_id}")
    def get_inspection(
        inspection_id: str,
        identity: dict = Depends(require_role("viewer")),
    ):
        return _public_record(store.get_inspection(inspection_id))

    @app.get("/api/v1/inspections/{inspection_id}/image")
    def get_source_image(
        inspection_id: str,
        identity: dict = Depends(require_role("viewer")),
    ):
        path = store.image_path(inspection_id)
        record = store.get_inspection(inspection_id)
        return FileResponse(path, filename=record["source_filename"], content_disposition_type="inline")

    @app.get("/api/v1/inspections/{inspection_id}/artifacts")
    def list_artifacts(
        inspection_id: str,
        identity: dict = Depends(require_role("viewer")),
    ):
        return {"items": store.list_artifacts(inspection_id)}

    @app.get("/api/v1/inspections/{inspection_id}/artifacts/{artifact_id}")
    def get_artifact(
        inspection_id: str,
        artifact_id: str,
        identity: dict = Depends(require_role("viewer")),
    ):
        record = store.get_artifact(inspection_id, artifact_id)
        return FileResponse(
            store.artifact_path(inspection_id, artifact_id),
            media_type=record["content_type"],
            filename=record["filename"],
            content_disposition_type=(
                "inline" if record["content_type"].startswith("image/") else "attachment"
            ),
        )

    @app.post("/api/v1/inspections/{inspection_id}/artifacts", status_code=201)
    async def attach_artifact(
        inspection_id: str,
        kind: str = Form(...),
        file: UploadFile = File(...),
        identity: dict = Depends(require_role("operator")),
    ):
        content = await file.read(max_upload_bytes + 1)
        if len(content) > max_upload_bytes:
            raise HTTPException(status_code=413, detail="artifact exceeds configured size limit")
        try:
            artifact = service.attach_artifact(
                inspection_id=inspection_id, kind=kind,
                filename=file.filename or "artifact.bin",
                content=content, content_type=file.content_type or "application/octet-stream",
                actor=identity["actor"], role=identity["role"],
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return artifact

    @app.get("/api/v1/inspections/{inspection_id}/events")
    def list_inspection_events(
        inspection_id: str,
        after_sequence: int = 0,
        identity: dict = Depends(require_role("viewer")),
    ):
        return {"items": store.list_events(inspection_id, after_sequence=after_sequence)}

    @app.get("/api/v1/inspections/{inspection_id}/report.json")
    def export_json(
        inspection_id: str,
        identity: dict = Depends(require_role("viewer")),
    ):
        record = store.get_inspection(inspection_id)
        if record["report"] is None:
            raise HTTPException(status_code=409, detail="inspection report is not available yet")
        return _public_record(record)["report"]

    @app.get("/api/v1/inspections/{inspection_id}/report.csv")
    def export_csv(
        inspection_id: str,
        identity: dict = Depends(require_role("viewer")),
    ):
        record = store.get_inspection(inspection_id)
        report = _public_record(record)["report"]
        if report is None:
            raise HTTPException(status_code=409, detail="inspection report is not available yet")
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["inspection_id", "status", "quality_status", "stage", "stage_status",
                         "duration_ms", "error", "model_and_data_provenance"])
        stages = report.get("stages") or [{}]
        for stage in stages:
            writer.writerow([
                inspection_id, record["status"],
                (report.get("quality") or {}).get("status", "NOT_REPORTED"),
                stage.get("name", ""), stage.get("status", ""),
                stage.get("duration_ms", ""), stage.get("error", ""),
                json.dumps(report.get("provenance") or {}, ensure_ascii=False),
            ])
        return Response(
            content=output.getvalue(), media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="wameed-{inspection_id}.csv"'},
        )

    @app.get("/api/v1/inspections/{inspection_id}/report.pdf")
    def export_pdf(
        inspection_id: str,
        identity: dict = Depends(require_role("viewer")),
    ):
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.pdfgen import canvas
        except ImportError as exc:
            raise HTTPException(status_code=501, detail="PDF export requires reportlab") from exc
        record = store.get_inspection(inspection_id)
        report = record["report"]
        if report is None:
            raise HTTPException(status_code=409, detail="inspection report is not available yet")
        output = io.BytesIO()
        page = canvas.Canvas(output, pagesize=A4)
        width, height = A4
        y = height - 48

        def line(value: str, *, leading: int = 16):
            nonlocal y
            if y < 54:
                page.showPage()
                y = height - 48
            safe_value = str(value).encode("ascii", "replace").decode("ascii")
            page.drawString(42, y, safe_value[:115])
            y -= leading

        page.setTitle(f"Wameed inspection {inspection_id}")
        line("Wameed — Electroluminescence Inspection Report", leading=24)
        line(f"Inspection: {inspection_id}")
        line(f"Status: {record['status']}")
        line(f"Created UTC: {record['created_utc']}")
        line(f"Source: {record['source_filename']}  SHA-256: {record['source_sha256']}")
        line(f"Pipeline configuration: {record['config_id']}")
        line(f"Quality gate: {(report.get('quality') or {}).get('status', 'NOT_REPORTED')}", leading=20)
        line("Processing stages:")
        for stage in report.get("stages", []):
            line(f"- {stage.get('name')}: {stage.get('status')} | {stage.get('duration_ms')} ms")
        line(f"Warnings: {len(report.get('warnings', []))}")
        for warning in report.get("warnings", []):
            line(f"- {warning}")
        line("Electrical diagnostics: only shown when independent evidence is attached and validated.")
        line("Power-loss estimates are not measured watts; see calibration and protocol metadata.")
        line("Report schema: " + str(report.get("report_schema_version", "unknown")))
        line("Provenance: " + json.dumps(report.get("provenance") or {}, ensure_ascii=True)[:400])
        page.save()
        return Response(
            output.getvalue(), media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="wameed-{inspection_id}.pdf"'},
        )

    @app.get("/api/v1/audit/verify")
    def verify_audit(identity: dict = Depends(require_role("admin"))):
        return store.verify_audit_chain()

    @app.websocket("/ws/inspections/{inspection_id}")
    async def inspection_events(websocket: WebSocket, inspection_id: str):
        await websocket.accept()
        try:
            auth_payload = await asyncio.wait_for(websocket.receive_json(), timeout=5)
        except (asyncio.TimeoutError, ValueError, WebSocketDisconnect):
            await websocket.close(code=4401)
            return
        candidate = auth_payload.get("token", "") if isinstance(auth_payload, dict) else ""
        role = None
        for token, token_role in configured_tokens.items():
            if isinstance(candidate, str) and secrets.compare_digest(candidate, token):
                role = token_role
        if role is None or _ROLE_LEVEL[role] < _ROLE_LEVEL["viewer"]:
            await websocket.close(code=4401)
            return
        try:
            store.get_inspection(inspection_id)
        except InspectionNotFound:
            await websocket.close(code=4404)
            return
        sequence = 0
        try:
            for _ in range(1200):
                events = store.list_events(inspection_id, after_sequence=sequence)
                for event in events:
                    sequence = event["sequence"]
                    await websocket.send_json(event)
                record = store.get_inspection(inspection_id)
                if record["status"] in {"COMPLETE", "PARTIAL", "FAILED"}:
                    await websocket.send_json({"event_type": "INSPECTION_TERMINAL",
                                               "status": record["status"]})
                    break
                await asyncio.sleep(0.25)
        except WebSocketDisconnect:
            return
        finally:
            try:
                await websocket.close()
            except RuntimeError:
                pass

    return app
