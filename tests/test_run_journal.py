from __future__ import annotations

import hashlib
import json
import os
import sys

import pytest

from wameed.runtime.run_journal import (
    RunJournal,
    RunManifestError,
    RunStepError,
    artifact_inventory,
    execute_step,
    validate_run_manifest,
)


def _journal(tmp_path):
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    manifest = {
        "schema_version": "wameed.full-run.v2",
        "status": "RUNNING",
        "steps": [],
    }
    journal = RunJournal(run_dir / "run_manifest.json", manifest, run_dir)
    journal.save()
    return run_dir, manifest, journal


def test_run_journal_persists_running_state_before_child_process(tmp_path):
    run_dir, _, journal = _journal(tmp_path)
    record = journal.start_step(
        "example", [sys.executable, "-c", "pass"], "logs/example.log"
    )

    persisted = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))
    assert persisted["current_step"] == "example"
    assert persisted["steps"][0]["status"] == "RUNNING"
    assert record["status"] == "RUNNING"


def test_execute_step_streams_output_and_persists_completion(tmp_path):
    run_dir, _, journal = _journal(tmp_path)
    record = execute_step(
        "success",
        [sys.executable, "-c", "print('runner-ok')"],
        run_dir,
        journal,
        timeout_seconds=10,
        cwd=tmp_path,
        env=os.environ.copy(),
    )

    assert record["status"] == "COMPLETE"
    assert record["return_code"] == 0
    assert record["duration_seconds"] >= 0
    assert "runner-ok" in (run_dir / "logs" / "success.log").read_text(encoding="utf-8")
    persisted = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))
    assert persisted["steps"][0]["status"] == "COMPLETE"
    assert persisted["current_step"] is None


def test_execute_step_records_nonzero_exit_and_keeps_log(tmp_path):
    run_dir, _, journal = _journal(tmp_path)
    with pytest.raises(RunStepError, match="exit code 7"):
        execute_step(
            "failure",
            [sys.executable, "-c", "import sys; print('failed-output'); sys.exit(7)"],
            run_dir,
            journal,
            timeout_seconds=10,
            cwd=tmp_path,
            env=os.environ.copy(),
        )

    record = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))["steps"][0]
    assert record["status"] == "FAILED"
    assert record["return_code"] == 7
    assert record["error_type"] == "SubprocessExit"
    assert "failed-output" in (run_dir / "logs" / "failure.log").read_text(encoding="utf-8")


def test_execute_step_kills_timed_out_process_and_records_deadline(tmp_path):
    run_dir, _, journal = _journal(tmp_path)
    with pytest.raises(RunStepError, match="timed out"):
        execute_step(
            "timeout",
            [sys.executable, "-c", "import time; time.sleep(5)"],
            run_dir,
            journal,
            timeout_seconds=0.05,
            cwd=tmp_path,
            env=os.environ.copy(),
        )

    record = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))["steps"][0]
    assert record["status"] == "FAILED"
    assert record["error_type"] == "StepTimeout"
    assert record["timeout_seconds"] == pytest.approx(0.05)


def test_journal_skips_and_final_artifact_inventory_are_persisted(tmp_path):
    run_dir, _, journal = _journal(tmp_path)
    output = run_dir / "reports" / "small.json"
    output.parent.mkdir()
    output.write_text('{"ok": true}', encoding="utf-8")
    expected_digest = hashlib.sha256(output.read_bytes()).hexdigest()

    journal.skip_step(
        "optional",
        status="SKIPPED_NOT_CONFIGURED",
        reason="no optional input was provided",
    )
    journal.finalize("SOFTWARE_PIPELINE_COMPLETE_PENDING_DOMAIN_REVIEW")

    persisted = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))
    assert persisted["status"] == "SOFTWARE_PIPELINE_COMPLETE_PENDING_DOMAIN_REVIEW"
    assert persisted["steps"][0]["status"] == "SKIPPED_NOT_CONFIGURED"
    artifacts = {item["path"]: item for item in persisted["artifacts"]}
    assert artifacts["reports/small.json"]["sha256"] == expected_digest
    assert "run_manifest.json" not in artifacts
    assert not (run_dir / "run_manifest.json.tmp").exists()


def test_artifact_inventory_marks_large_files_without_hashing_them(tmp_path):
    run_dir = tmp_path / "artifacts"
    run_dir.mkdir()
    (run_dir / "large.bin").write_bytes(b"abcdef")

    result = artifact_inventory(run_dir, max_hash_bytes=4)
    assert result == [{
        "path": "large.bin",
        "size_bytes": 6,
        "sha256": None,
        "digest_status": "SIZE_ONLY_HASH_LIMIT",
    }]


def test_run_journal_refuses_non_skipped_status_for_skip_entry(tmp_path):
    _, _, journal = _journal(tmp_path)
    with pytest.raises(ValueError, match="must start with SKIPPED"):
        journal.skip_step("bad", status="COMPLETE", reason="invalid call")


def test_run_journal_rejects_duplicate_steps_and_traversal_paths(tmp_path):
    _, _, journal = _journal(tmp_path)
    journal.skip_step("same", status="SKIPPED_NOT_CONFIGURED", reason="optional")
    with pytest.raises(ValueError, match="duplicate step name"):
        journal.record_completed("same")
    with pytest.raises(RunManifestError, match="safe path"):
        journal.start_step("unsafe", ["true"], "../outside.log")


def test_run_journal_requires_exactly_one_running_step(tmp_path):
    _, manifest, _ = _journal(tmp_path)
    manifest["steps"].append({"step": "dangling", "status": "RUNNING"})
    with pytest.raises(RunManifestError, match="requires current_step"):
        validate_run_manifest(manifest)


def test_run_journal_cannot_finalize_with_active_step(tmp_path):
    _, _, journal = _journal(tmp_path)
    journal.start_step("active", ["true"], "logs/active.log")
    with pytest.raises(ValueError, match="while a step is RUNNING"):
        journal.finalize("COMPLETE")


@pytest.mark.skipif(os.name == "nt", reason="POSIX process group assertion")
def test_timeout_kills_descendant_processes(tmp_path):
    run_dir, _, journal = _journal(tmp_path)
    sentinel = tmp_path / "child-survived.txt"
    child_code = (
        "import pathlib,time; time.sleep(1.0); "
        f"pathlib.Path({str(sentinel)!r}).write_text('survived')"
    )
    parent_code = (
        "import subprocess,sys,time; "
        f"subprocess.Popen([sys.executable, '-c', {child_code!r}]); "
        "time.sleep(10)"
    )
    with pytest.raises(RunStepError, match="timed out"):
        execute_step(
            "tree_timeout",
            [sys.executable, "-c", parent_code],
            run_dir,
            journal,
            timeout_seconds=0.1,
            cwd=tmp_path,
            env=os.environ.copy(),
        )
    import time

    time.sleep(1.2)
    assert not sentinel.exists()


def test_manifest_rejects_terminal_active_step_and_artifact_escape():
    with pytest.raises(RunManifestError, match="terminal run status"):
        validate_run_manifest({
            "status": "COMPLETE",
            "current_step": "train",
            "steps": [{"step": "train", "status": "RUNNING"}],
        })
    with pytest.raises(RunManifestError, match="safe path"):
        validate_run_manifest({
            "status": "COMPLETE",
            "steps": [],
            "artifacts": [{"path": "../outside.bin"}],
        })
