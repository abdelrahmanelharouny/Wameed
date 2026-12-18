"""SQLite-backed inspection records, evidence files and hash-chained audit events."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonical_json(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class InspectionNotFound(KeyError):
    """Inspection or attached artifact does not exist."""


class InspectionStore:
    """Small single-node store; each operation gets its own SQLite connection.

    Image/evidence files are stored under the supplied root. Database rows retain
    paths relative to that root, never client-controlled absolute paths.
    """

    def __init__(self, root: str | Path):
        self.root = Path(root).expanduser().resolve()
        self.images_dir = self.root / "images"
        self.artifacts_dir = self.root / "artifacts"
        self.images_dir.mkdir(parents=True, exist_ok=True)
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)
        self.database_path = self.root / "wameed.sqlite3"
        self._initialize()

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.database_path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=30000")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS inspections (
                    inspection_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    created_utc TEXT NOT NULL,
                    updated_utc TEXT NOT NULL,
                    source_filename TEXT NOT NULL,
                    source_path TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    config_id TEXT NOT NULL,
                    report_json TEXT,
                    error TEXT,
                    actor TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_inspections_created
                    ON inspections(created_utc DESC);
                CREATE INDEX IF NOT EXISTS idx_inspections_status
                    ON inspections(status);
                CREATE TABLE IF NOT EXISTS audit_events (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    timestamp_utc TEXT NOT NULL,
                    inspection_id TEXT,
                    actor TEXT NOT NULL,
                    role TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    previous_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL,
                    FOREIGN KEY(inspection_id) REFERENCES inspections(inspection_id)
                );
                CREATE INDEX IF NOT EXISTS idx_audit_inspection
                    ON audit_events(inspection_id, sequence);
                CREATE TABLE IF NOT EXISTS inspection_artifacts (
                    artifact_id TEXT PRIMARY KEY,
                    inspection_id TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    content_type TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    created_utc TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    FOREIGN KEY(inspection_id) REFERENCES inspections(inspection_id)
                );
                CREATE INDEX IF NOT EXISTS idx_artifacts_inspection
                    ON inspection_artifacts(inspection_id, created_utc);
                """
            )

    def _append_event(
        self,
        db: sqlite3.Connection,
        *,
        inspection_id: str | None,
        actor: str,
        role: str,
        event_type: str,
        details: dict,
    ) -> dict:
        previous = db.execute(
            "SELECT event_hash FROM audit_events ORDER BY sequence DESC LIMIT 1"
        ).fetchone()
        previous_hash = previous["event_hash"] if previous else "0" * 64
        event = {
            "event_id": uuid.uuid4().hex,
            "timestamp_utc": utc_now(),
            "inspection_id": inspection_id,
            "actor": actor,
            "role": role,
            "event_type": event_type,
            "details": details,
            "previous_hash": previous_hash,
        }
        digest = hashlib.sha256(canonical_json(event).encode("utf-8")).hexdigest()
        db.execute(
            """INSERT INTO audit_events
               (event_id,timestamp_utc,inspection_id,actor,role,event_type,details_json,
                previous_hash,event_hash)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                event["event_id"], event["timestamp_utc"], inspection_id, actor, role,
                event_type, canonical_json(details), previous_hash, digest,
            ),
        )
        return {**event, "event_hash": digest}

    def create_inspection(
        self,
        *,
        inspection_id: str,
        source_filename: str,
        source_path: str,
        source_sha256: str,
        config_id: str,
        actor: str,
        role: str,
    ) -> dict:
        now = utc_now()
        with self._connect() as db:
            db.execute(
                """INSERT INTO inspections
                   (inspection_id,status,created_utc,updated_utc,source_filename,
                    source_path,source_sha256,config_id,actor)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (
                    inspection_id, "RECEIVED", now, now, source_filename,
                    source_path, source_sha256, config_id, actor,
                ),
            )
            self._append_event(
                db, inspection_id=inspection_id, actor=actor, role=role,
                event_type="INSPECTION_RECEIVED",
                details={"source_filename": source_filename, "config_id": config_id,
                         "source_sha256": source_sha256},
            )
        return self.get_inspection(inspection_id)

    def update_inspection(
        self,
        inspection_id: str,
        *,
        status: str,
        actor: str,
        role: str,
        report: dict | None = None,
        error: str | None = None,
    ) -> dict:
        allowed = {"RECEIVED", "PROCESSING", "COMPLETE", "PARTIAL", "FAILED"}
        if status not in allowed:
            raise ValueError(f"unsupported inspection status: {status}")
        now = utc_now()
        report_json = canonical_json(report) if report is not None else None
        with self._connect() as db:
            existing = db.execute(
                "SELECT status FROM inspections WHERE inspection_id=?",
                (inspection_id,),
            ).fetchone()
            if existing is None:
                raise InspectionNotFound(inspection_id)
            db.execute(
                """UPDATE inspections SET status=?,updated_utc=?,
                   report_json=COALESCE(?,report_json),error=? WHERE inspection_id=?""",
                (status, now, report_json, error, inspection_id),
            )
            self._append_event(
                db, inspection_id=inspection_id, actor=actor, role=role,
                event_type=f"INSPECTION_{status}",
                details={"previous_status": existing["status"], "error": error},
            )
        return self.get_inspection(inspection_id)

    def get_inspection(self, inspection_id: str) -> dict:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM inspections WHERE inspection_id=?",
                (inspection_id,),
            ).fetchone()
        if row is None:
            raise InspectionNotFound(inspection_id)
        result = dict(row)
        result["report"] = json.loads(result.pop("report_json")) if result.get("report_json") else None
        return result

    def list_inspections(self, *, limit: int = 50, offset: int = 0) -> list[dict]:
        if not 1 <= limit <= 200 or offset < 0:
            raise ValueError("limit must be 1..200 and offset must be non-negative")
        with self._connect() as db:
            rows = db.execute(
                """SELECT inspection_id,status,created_utc,updated_utc,source_filename,
                          source_sha256,config_id,error,actor
                   FROM inspections ORDER BY created_utc DESC LIMIT ? OFFSET ?""",
                (limit, offset),
            ).fetchall()
        return [dict(row) for row in rows]

    def image_path(self, inspection_id: str) -> Path:
        record = self.get_inspection(inspection_id)
        relative = Path(record["source_path"])
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("stored image path is invalid")
        resolved = (self.root / relative).resolve()
        resolved.relative_to(self.root)
        if not resolved.is_file():
            raise InspectionNotFound(f"source image missing for {inspection_id}")
        return resolved

    def add_artifact(
        self,
        *,
        artifact_id: str,
        inspection_id: str,
        kind: str,
        file_path: str,
        filename: str,
        content_type: str,
        sha256: str,
        actor: str,
        role: str,
    ) -> dict:
        self.get_inspection(inspection_id)
        relative = Path(file_path)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("artifact path must be relative to storage root")
        resolved = (self.root / relative).resolve()
        resolved.relative_to(self.root)
        if not resolved.is_file():
            raise ValueError("artifact file must exist inside storage root")
        now = utc_now()
        with self._connect() as db:
            db.execute(
                """INSERT INTO inspection_artifacts
                   (artifact_id,inspection_id,kind,file_path,filename,content_type,
                    sha256,created_utc,actor) VALUES (?,?,?,?,?,?,?,?,?)""",
                (artifact_id, inspection_id, kind, relative.as_posix(), filename,
                 content_type, sha256, now, actor),
            )
            self._append_event(
                db, inspection_id=inspection_id, actor=actor, role=role,
                event_type="ARTIFACT_ATTACHED",
                details={"artifact_id": artifact_id, "kind": kind, "filename": filename,
                         "sha256": sha256},
            )
        return self.get_artifact(inspection_id, artifact_id)

    def get_artifact(self, inspection_id: str, artifact_id: str) -> dict:
        with self._connect() as db:
            row = db.execute(
                """SELECT * FROM inspection_artifacts
                   WHERE inspection_id=? AND artifact_id=?""",
                (inspection_id, artifact_id),
            ).fetchone()
        if row is None:
            raise InspectionNotFound(artifact_id)
        return dict(row)

    def list_artifacts(self, inspection_id: str) -> list[dict]:
        self.get_inspection(inspection_id)
        with self._connect() as db:
            rows = db.execute(
                """SELECT artifact_id,inspection_id,kind,filename,content_type,
                          sha256,created_utc,actor
                   FROM inspection_artifacts WHERE inspection_id=?
                   ORDER BY created_utc""",
                (inspection_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def artifact_path(self, inspection_id: str, artifact_id: str) -> Path:
        record = self.get_artifact(inspection_id, artifact_id)
        relative = Path(record["file_path"])
        resolved = (self.root / relative).resolve()
        resolved.relative_to(self.root)
        if not resolved.is_file():
            raise InspectionNotFound(artifact_id)
        return resolved

    def list_events(self, inspection_id: str, *, after_sequence: int = 0) -> list[dict]:
        self.get_inspection(inspection_id)
        with self._connect() as db:
            rows = db.execute(
                """SELECT * FROM audit_events
                   WHERE inspection_id=? AND sequence>?
                   ORDER BY sequence""",
                (inspection_id, after_sequence),
            ).fetchall()
        return [
            {
                "sequence": row["sequence"],
                "event_id": row["event_id"],
                "timestamp_utc": row["timestamp_utc"],
                "inspection_id": row["inspection_id"],
                "actor": row["actor"],
                "role": row["role"],
                "event_type": row["event_type"],
                "details": json.loads(row["details_json"]),
                "previous_hash": row["previous_hash"],
                "event_hash": row["event_hash"],
            }
            for row in rows
        ]

    def verify_audit_chain(self) -> dict:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM audit_events ORDER BY sequence").fetchall()
        previous_hash = "0" * 64
        for row in rows:
            event = {
                "event_id": row["event_id"],
                "timestamp_utc": row["timestamp_utc"],
                "inspection_id": row["inspection_id"],
                "actor": row["actor"],
                "role": row["role"],
                "event_type": row["event_type"],
                "details": json.loads(row["details_json"]),
                "previous_hash": row["previous_hash"],
            }
            if row["previous_hash"] != previous_hash:
                return {"valid": False, "events_checked": row["sequence"] - 1,
                        "failed_sequence": row["sequence"], "reason": "previous_hash_mismatch"}
            actual = hashlib.sha256(canonical_json(event).encode("utf-8")).hexdigest()
            if actual != row["event_hash"]:
                return {"valid": False, "events_checked": row["sequence"] - 1,
                        "failed_sequence": row["sequence"], "reason": "event_hash_mismatch"}
            previous_hash = actual
        return {"valid": True, "events_checked": len(rows), "failed_sequence": None}
