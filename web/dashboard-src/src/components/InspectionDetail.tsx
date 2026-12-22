import { useEffect, useState, type FormEvent } from "react";
import { Download, Paperclip, X } from "lucide-react";
import { attachArtifact, downloadAuthenticated, fetchArtifacts, fetchEvents } from "../api/client";
import type {
  ArtifactKind,
  ArtifactRecord,
  AuditEvent,
  InspectionDetailRecord,
  UserIdentity,
} from "../types/wameed";
import { ElCanvasViewer } from "./ElCanvasViewer";
import { EvidenceStateBanner, StatusBadge } from "./StatusBadge";

type DetailTab = "quality" | "ml" | "geometry" | "electrical" | "traceability";

interface InspectionDetailProps {
  inspection: InspectionDetailRecord;
  identity: UserIdentity | null;
  onClose: () => void;
}

function formatDate(value?: string | null): string {
  if (!value) return "—";
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? value : d.toLocaleString();
}

export function InspectionDetail({ inspection, identity, onClose }: InspectionDetailProps) {
  const [tab, setTab] = useState<DetailTab>("quality");
  const [artifacts, setArtifacts] = useState<ArtifactRecord[]>([]);
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [artifactKind, setArtifactKind] = useState<ArtifactKind>("overlay");
  const [artifactFile, setArtifactFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [actionMessage, setActionMessage] = useState<{ text: string; error?: boolean } | null>(null);

  const report = inspection.report;
  const stages = report?.stages ?? [];
  const totalMs =
    report?.total_duration_ms ??
    stages.reduce((sum, s) => sum + Number(s.duration_ms ?? 0), 0);
  const maxStageMs = Math.max(1, ...stages.map((s) => Number(s.duration_ms ?? 0)));
  const canAttach = Boolean(identity?.permissions.can_attach_artifacts);
  const base = `/api/v1/inspections/${encodeURIComponent(inspection.inspection_id)}`;

  useEffect(() => {
    let cancelled = false;
    setActionMessage(null);
    Promise.all([
      fetchArtifacts(inspection.inspection_id).catch(() => []),
      fetchEvents(inspection.inspection_id).catch(() => []),
    ]).then(([artList, evList]) => {
      if (!cancelled) {
        setArtifacts(artList);
        setEvents(evList);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [inspection.inspection_id, inspection.status]);

  async function handleAttach(event: FormEvent) {
    event.preventDefault();
    if (!artifactFile) return;
    setUploading(true);
    setActionMessage(null);
    try {
      const created = await attachArtifact(inspection.inspection_id, artifactKind, artifactFile);
      setArtifacts((prev) => [...prev, created]);
      setArtifactFile(null);
      const updatedEvents = await fetchEvents(inspection.inspection_id).catch(() => events);
      setEvents(updatedEvents);
      setActionMessage({ text: `Attached ${created.kind}: ${created.filename}` });
    } catch (err) {
      setActionMessage({
        text: err instanceof Error ? err.message : "Failed to attach artifact",
        error: true,
      });
    } finally {
      setUploading(false);
    }
  }

  async function handleDownload(path: string, filename: string) {
    setActionMessage(null);
    try {
      await downloadAuthenticated(path, filename);
    } catch (err) {
      setActionMessage({
        text: err instanceof Error ? err.message : "Download failed",
        error: true,
      });
    }
  }

  const classification = report?.classification ?? null;
  const detection = report?.detection ?? null;
  const segmentation = report?.segmentation ?? null;
  const geometry = report?.geometry ?? null;
  const electrical = report?.electrical_diagnostics ?? null;
  const electricalState = electrical?.electrical_state ?? "NOT_MEASURED";
  const hasElectricalEvidence = artifacts.some((a) => a.kind === "electrical_evidence");

  return (
    <section className="detail-panel detail-hud" aria-label="Inspection detail">
      <div className="hud-topbar">
        <div className="hud-topbar-title">
          <p className="hud-eyebrow">INSPECTION RECORD</p>
          <h2 className="mono">
            {inspection.inspection_id.slice(0, 12)}… · {inspection.source_filename}
          </h2>
          <p className="hud-meta">
            Pipeline: <code>{inspection.config_id}</code> · Created: {formatDate(inspection.created_utc)}
          </p>
        </div>

        <div className="hud-topbar-kpis">
          <div className="hud-kpi">
            <span>Processing Status</span>
            <StatusBadge label={inspection.status} />
          </div>
          <div className="hud-kpi">
            <span>Quality Gate (P4)</span>
            <StatusBadge label={report?.quality?.status ?? "NOT REPORTED"} />
          </div>
          <div className="hud-kpi">
            <span>Total Pipeline Time</span>
            <strong className="mono">{totalMs > 0 ? `${totalMs.toFixed(1)} ms` : "—"}</strong>
          </div>
          <button type="button" className="hud-btn" onClick={onClose}>
            <X size={14} /> Close
          </button>
        </div>
      </div>

      <div className="hud-3col">
        {/* LEFT RAIL: Status/Summary + Exports + Artifacts + Event Timeline */}
        <aside className="hud-rail hud-rail-left">
          <div className="hud-card">
            <div className="hud-card-head">
              <h3>Record &amp; Exports</h3>
              <span className="hud-tag">P13</span>
            </div>
            <dl className="hud-kv">
              <dt>Source SHA-256</dt>
              <dd className="mono">{inspection.source_sha256}</dd>
              <dt>Schema Version</dt>
              <dd className="mono">{report?.report_schema_version ?? "—"}</dd>
              <dt>Config</dt>
              <dd className="mono">{inspection.config_id}</dd>
              <dt>Recorded Actor</dt>
              <dd className="mono">{inspection.actor}</dd>
              <dt>Started UTC</dt>
              <dd>{formatDate(report?.started_utc ?? inspection.created_utc)}</dd>
            </dl>
            <div className="hud-export-row">
              <button
                type="button"
                className="hud-btn hud-btn-sm"
                onClick={() => handleDownload(`${base}/report.json`, `wameed-${inspection.inspection_id}.json`)}
              >
                <Download size={13} /> JSON report
              </button>
              <button
                type="button"
                className="hud-btn hud-btn-sm"
                onClick={() => handleDownload(`${base}/report.csv`, `wameed-${inspection.inspection_id}.csv`)}
              >
                <Download size={13} /> CSV summary
              </button>
              <button
                type="button"
                className="hud-btn hud-btn-sm"
                onClick={() => handleDownload(`${base}/report.pdf`, `wameed-${inspection.inspection_id}.pdf`)}
              >
                <Download size={13} /> PDF report
              </button>
            </div>
          </div>

          <div className="hud-card">
            <div className="hud-card-head">
              <h3 style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                <Paperclip size={14} /> Evidence Artifacts ({artifacts.length})
              </h3>
              <span className="hud-tag">P7/P13</span>
            </div>
            {artifacts.length === 0 ? (
              <p className="hud-muted">
                No overlays, masks, or electrical evidence files attached yet.
              </p>
            ) : (
              <div className="artifact-list">
                {artifacts.map((art) => (
                  <button
                    key={art.artifact_id}
                    type="button"
                    className="hud-btn hud-btn-sm"
                    onClick={() =>
                      handleDownload(
                        `${base}/artifacts/${encodeURIComponent(art.artifact_id)}`,
                        art.filename,
                      )
                    }
                  >
                    <Download size={12} /> {art.kind} · {art.filename}
                  </button>
                ))}
              </div>
            )}

            {canAttach && (
              <form className="hud-artifact-form" onSubmit={handleAttach}>
                <select
                  className="hud-select"
                  aria-label="Artifact kind"
                  value={artifactKind}
                  onChange={(e) => setArtifactKind(e.target.value as ArtifactKind)}
                >
                  <option value="overlay">overlay (image)</option>
                  <option value="mask">mask (image)</option>
                  <option value="electrical_evidence">electrical_evidence (JSON)</option>
                  <option value="attachment">attachment (file)</option>
                </select>
                <input
                  className="hud-input"
                  type="file"
                  aria-label="Artifact file"
                  onChange={(e) => setArtifactFile(e.target.files?.[0] ?? null)}
                  required
                />
                <button type="submit" className="hud-btn" disabled={uploading || !artifactFile}>
                  {uploading ? "Uploading…" : "Attach"}
                </button>
              </form>
            )}
            {actionMessage && (
              <div className={`hud-msg ${actionMessage.error ? "error" : ""}`}>
                {actionMessage.text}
              </div>
            )}
          </div>

          <div className="hud-card">
            <div className="hud-card-head">
              <h3>Audit Event Timeline ({events.length})</h3>
              <span className="hud-tag">SHA-256</span>
            </div>
            {events.length === 0 ? (
              <p className="hud-muted">No audit events loaded.</p>
            ) : (
              <div className="hud-table-wrap">
                <table className="hud-table">
                  <thead>
                    <tr><th>#</th><th>Event</th><th>Role</th><th>Hash</th></tr>
                  </thead>
                  <tbody>
                    {events.map((ev) => (
                      <tr key={ev.event_id}>
                        <td className="mono">{ev.sequence}</td>
                        <td className="mono">{ev.event_type}</td>
                        <td>{ev.role}</td>
                        <td className="mono">{ev.event_hash.slice(0, 8)}…</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </aside>

        {/* CENTER HERO: Large Raw EL Canvas Viewer */}
        <div className="hud-center">
          <div className="hud-card hud-canvas-frame">
            <ElCanvasViewer inspectionId={inspection.inspection_id} report={report} artifacts={artifacts} />
          </div>
        </div>

        {/* RIGHT RAIL: Electrical State Card + 5-Tab Evidence Inspector */}
        <aside className="hud-rail hud-rail-right">
          <div className={`hud-state-card ${electricalState === "MEASURED" ? "measured" : ""}`}>
            <p className="hud-state-label">GATE OUTPUT</p>
            <p className="hud-state-heading">ELECTRICAL STATE =</p>
            <p className="hud-state-value mono">{electricalState}</p>
          </div>
          <div className="hud-card hud-inspector-card">
            <div className="hud-tab-bar" role="tablist" aria-label="Inspection evidence tabs">
              {([
                ["quality", "Quality & Stages (P4)"],
                ["ml", "ML & Defects (P5–P7)"],
                ["geometry", "Geometry (P8)"],
                ["electrical", "Electrical & Power (P9–P10)"],
                ["traceability", "Traceability & Export (P11–P13)"],
              ] as Array<[DetailTab, string]>).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  role="tab"
                  aria-selected={tab === key}
                  className={`hud-tab-btn ${tab === key ? "active" : ""}`}
                  onClick={() => setTab(key)}
                >
                  {label}
                </button>
              ))}
            </div>

            {tab === "quality" && (
              <div className="hud-stack">
                {!report ? (
                  <EvidenceStateBanner tone="neutral" title="Report Pending">
                    No processing report has been recorded yet for this inspection.
                  </EvidenceStateBanner>
                ) : (
                  <>
                    <EvidenceStateBanner
                      tone={report.quality?.status === "PASS" ? "ok" : report.quality?.status === "RETAKE" ? "bad" : "warn"}
                      title={`Quality Gate: ${report.quality?.status ?? "NOT REPORTED"}${report.needs_review ? " · Needs Human Review" : ""}`}
                    >
                      {(report.quality?.reasons && report.quality.reasons.length > 0)
                        ? report.quality.reasons.join("; ")
                        : report.completion_state || "No quality warnings reported."}
                    </EvidenceStateBanner>

                    <div className="hud-sub-card">
                      <div className="hud-sub-head">
                        <span>Executed Pipeline Stages</span>
                        <span className="mono hud-muted">{stages.length} stage(s)</span>
                      </div>
                      {stages.length === 0 ? (
                        <p className="hud-muted">No stage records present.</p>
                      ) : (
                        stages.map((stage) => {
                          const ms = Number(stage.duration_ms ?? 0);
                          const pct = stage.status === "skipped" ? 0 : Math.max(4, Math.min(100, (ms / maxStageMs) * 100));
                          return (
                            <div key={stage.name} className="hud-stage-row">
                              <span className="mono hud-stage-name">{stage.name}</span>
                              <StatusBadge label={stage.status} />
                              <div className="hud-bar-track">
                                <div
                                  className={`hud-bar-fill ${stage.status === "error" ? "error" : stage.status === "skipped" ? "skipped" : ""}`}
                                  style={{ width: `${pct}%` }}
                                />
                              </div>
                              <span className="mono hud-stage-ms">
                                {stage.duration_ms != null ? `${ms.toFixed(1)} ms` : "—"}
                              </span>
                            </div>
                          );
                        })
                      )}
                    </div>

                    <div className="hud-sub-card">
                      <div className="hud-sub-head">
                        <span>Image-Derived Summary</span>
                      </div>
                      <dl className="hud-kv">
                        <dt>Detected cells</dt>
                        <dd>{report.cells ? report.cells.length : "Not applicable (cell-level)"}</dd>
                        <dt>Structure mode</dt>
                        <dd>{String((report.structures as Record<string, unknown> | undefined)?.mode ?? "Not reported")}</dd>
                        <dt>Warnings</dt>
                        <dd>{report.warnings?.length ?? 0}</dd>
                        <dt>Invalidated outputs</dt>
                        <dd>
                          {report.partial_results?.invalidated_outputs?.length
                            ? report.partial_results.invalidated_outputs.join(", ")
                            : "None"}
                        </dd>
                      </dl>
                    </div>
                  </>
                )}
              </div>
            )}

            {tab === "ml" && (
              <div className="hud-stack">
                <div className="hud-sub-card">
                  <div className="hud-sub-head">
                    <span>Phase 5 — Severity Proxy Classification (ELPV)</span>
                    <StatusBadge label={classification ? (classification.uncertain ? "UNCERTAIN" : "AVAILABLE") : "NOT LOADED"} />
                  </div>
                  {!classification ? (
                    <EvidenceStateBanner tone="neutral" title="No Classification Checkpoint Active">
                      Phase 5 code is integrated, but no trained HOG+SVM or ResNet-18 checkpoint is attached to the inspection service yet. Severity-proxy levels (0, 1/3, 2/3, 1) are distinct from physical defect classes (ML-011).
                    </EvidenceStateBanner>
                  ) : (
                    <dl className="hud-kv">
                      <dt>Severity level</dt>
                      <dd>{String(classification.severity_label ?? classification.severity_proxy ?? "—")}</dd>
                      <dt>Confidence</dt>
                      <dd>{classification.confidence != null ? `${(classification.confidence * 100).toFixed(1)}%` : "—"}</dd>
                      <dt>Model version</dt>
                      <dd className="mono">{classification.model_version ?? "—"}</dd>
                    </dl>
                  )}
                </div>

                <div className="hud-sub-card">
                  <div className="hud-sub-head">
                    <span>Phase 6 — Defect Detection</span>
                    <StatusBadge label={detection ? `${detection.boxes?.length ?? 0} BOXES` : "NOT LOADED"} />
                  </div>
                  {!detection ? (
                    <EvidenceStateBanner tone="neutral" title="No Detector Checkpoint Active">
                      Bounding-box overlays automatically render on the EL canvas once a detector emits <code>report.detection.boxes</code>.
                    </EvidenceStateBanner>
                  ) : (detection.boxes?.length ?? 0) === 0 ? (
                    <p className="hud-muted">Detector ran ({detection.model_version ?? "unknown"}) and reported 0 candidate boxes.</p>
                  ) : (
                    <div className="hud-table-wrap">
                      <table className="hud-table">
                        <thead>
                          <tr><th>Class</th><th>Score</th><th>Box (x1,y1,x2,y2)</th></tr>
                        </thead>
                        <tbody>
                          {detection.boxes?.map((b, idx) => (
                            <tr key={idx}>
                              <td>{b.class_name}</td>
                              <td className="mono">{(b.score * 100).toFixed(1)}%</td>
                              <td className="mono">{Math.round(b.x1)},{Math.round(b.y1)},{Math.round(b.x2)},{Math.round(b.y2)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>

                <div className="hud-sub-card">
                  <div className="hud-sub-head">
                    <span>Phase 7 — Defect Segmentation</span>
                    <StatusBadge label={segmentation ? "AVAILABLE" : "NOT LOADED"} />
                  </div>
                  {!segmentation ? (
                    <EvidenceStateBanner tone="neutral" title="No Segmentation Checkpoint Active">
                      Attach a mask artifact via the panel on the left to inspect overlays on the EL canvas right now, or wire <code>report.segmentation</code> when trained MSPS weights are ready.
                    </EvidenceStateBanner>
                  ) : (
                    <dl className="hud-kv">
                      <dt>Coverage ratio</dt>
                      <dd>{segmentation.coverage_ratio != null ? `${(segmentation.coverage_ratio * 100).toFixed(2)}%` : "—"}</dd>
                      <dt>Threshold</dt>
                      <dd className="mono">{segmentation.threshold ?? "—"}</dd>
                      <dt>Model version</dt>
                      <dd className="mono">{segmentation.model_version ?? "—"}</dd>
                    </dl>
                  )}
                </div>
              </div>
            )}

            {tab === "geometry" && (
              <div className="hud-stack">
                {!geometry ? (
                  <EvidenceStateBanner tone="neutral" title="Phase 8 — Physical Calibration Not Run">
                    Pixel-space observations are available from Phase 4, but calibrated physical measurements (<code>mm</code> / <code>mm²</code>) require fiducial calibration and independent check-point validation.
                  </EvidenceStateBanner>
                ) : (
                  <>
                    <EvidenceStateBanner
                      tone={geometry.calibrated ? "ok" : "warn"}
                      title={geometry.calibrated ? "Calibrated Planar Geometry (mm)" : "Uncalibrated — Pixel Units Only"}
                    >
                      {geometry.calibrated
                        ? `Check-point error: ${geometry.check_point_error_mm ?? "—"} mm`
                        : "Do not treat pixel dimensions as physical millimeters until calibration gates pass."}
                    </EvidenceStateBanner>
                    <div className="hud-sub-card">
                      <div className="hud-sub-head">
                        <span>Geometry Metrics</span>
                      </div>
                      <dl className="hud-kv">
                        {(geometry.metrics ?? []).map((m, idx) => (
                          <div key={idx} style={{ display: "contents" }}>
                            <dt>{m.name}</dt>
                            <dd className="mono">{m.value} {m.unit ?? geometry.units ?? ""}</dd>
                          </div>
                        ))}
                      </dl>
                    </div>
                  </>
                )}
              </div>
            )}

            {tab === "electrical" && (
              <div className="hud-stack">
                <div className="hud-sub-card">
                  <div className="hud-sub-head">
                    <span>Phase 9 — Electrical Connectivity</span>
                    <StatusBadge label={electricalState} />
                  </div>
                  <EvidenceStateBanner
                    tone={electrical?.electrical_state === "MEASURED" ? "ok" : "warn"}
                    title={hasElectricalEvidence ? "Electrical Evidence Attached (Unvalidated)" : "Image Topology Is Not Electrical Continuity"}
                  >
                    {hasElectricalEvidence
                      ? "One or more electrical_evidence JSON files are attached. Verify specimen identity, calibration certificate, measurement protocol, and uncertainty before relying on values."
                      : "Busbar and finger observations in EL images do not measure electrical continuity. Electrical state remains NOT_MEASURED."}
                  </EvidenceStateBanner>
                </div>

                <div className="hud-sub-card">
                  <div className="hud-sub-head">
                    <span>Phase 10 — Conditional Power-Loss Estimate</span>
                    <StatusBadge
                      label={
                        electrical?.power_loss?.status === "ESTIMATED" && electrical.power_loss.calibration_metadata
                          ? "ESTIMATED"
                          : "NOT_ESTIMABLE"
                      }
                    />
                  </div>
                  {electrical?.power_loss?.status === "ESTIMATED" && electrical.power_loss.calibration_metadata ? (
                    <dl className="hud-kv">
                      <dt>Estimated loss (%)</dt>
                      <dd className="mono">{electrical.power_loss.estimated_loss_pct ?? "—"}</dd>
                      <dt>Uncertainty</dt>
                      <dd>{electrical.power_loss.uncertainty ?? "Not reported"}</dd>
                    </dl>
                  ) : (
                    <EvidenceStateBanner tone="warn" title="NOT_ESTIMABLE — Calibration Required (FR-013 / ML-010)">
                      Un-calibrated predictions are never presented as measured watts. Independent paired power measurements and calibration metadata are required before showing power-loss estimates.
                    </EvidenceStateBanner>
                  )}
                </div>
              </div>
            )}

            {tab === "traceability" && (
              <div className="hud-stack">
                <div className="hud-sub-card">
                  <div className="hud-sub-head">
                    <span>Traceability &amp; Exports (Phase 13)</span>
                  </div>
                  <dl className="hud-kv" style={{ marginBottom: 12 }}>
                    <dt>Source SHA-256</dt>
                    <dd className="mono">{inspection.source_sha256}</dd>
                    <dt>Schema Version</dt>
                    <dd className="mono">{report?.report_schema_version ?? "—"}</dd>
                    <dt>Recorded Actor</dt>
                    <dd className="mono">{inspection.actor}</dd>
                    <dt>Started UTC</dt>
                    <dd>{formatDate(report?.started_utc ?? inspection.created_utc)}</dd>
                  </dl>
                  <div className="hud-export-row">
                    <button type="button" className="hud-btn hud-btn-sm" onClick={() => handleDownload(`${base}/report.json`, `wameed-${inspection.inspection_id}.json`)}>
                      <Download size={13} /> JSON report
                    </button>
                    <button type="button" className="hud-btn hud-btn-sm" onClick={() => handleDownload(`${base}/report.csv`, `wameed-${inspection.inspection_id}.csv`)}>
                      <Download size={13} /> CSV summary
                    </button>
                    <button type="button" className="hud-btn hud-btn-sm" onClick={() => handleDownload(`${base}/report.pdf`, `wameed-${inspection.inspection_id}.pdf`)}>
                      <Download size={13} /> PDF report
                    </button>
                  </div>
                </div>

                <div className="hud-sub-card">
                  <div className="hud-sub-head">
                    <span>Audit Event Timeline ({events.length})</span>
                  </div>
                  {events.length === 0 ? (
                    <p className="hud-muted">No audit events loaded.</p>
                  ) : (
                    <div className="hud-table-wrap">
                      <table className="hud-table">
                        <thead>
                          <tr><th>#</th><th>Event</th><th>Role</th><th>Hash</th></tr>
                        </thead>
                        <tbody>
                          {events.map((ev) => (
                            <tr key={ev.event_id}>
                              <td className="mono">{ev.sequence}</td>
                              <td className="mono">{ev.event_type}</td>
                              <td>{ev.role}</td>
                              <td className="mono">{ev.event_hash.slice(0, 10)}…</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>

                {report?.provenance && (
                  <div className="hud-sub-card">
                    <div className="hud-sub-head">
                      <span>Provenance Snapshot</span>
                    </div>
                    <pre className="hud-json-box">{JSON.stringify(report.provenance, null, 2)}</pre>
                  </div>
                )}
              </div>
            )}
          </div>
        </aside>
      </div>
    </section>
  );
}
