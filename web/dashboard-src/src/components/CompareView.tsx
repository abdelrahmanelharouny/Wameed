import { useEffect, useState } from "react";
import { fetchBlob, fetchInspection } from "../api/client";
import type { InspectionDetailRecord, InspectionSummary, UserIdentity } from "../types/wameed";
import { EvidenceStateBanner, StatusBadge } from "./StatusBadge";

interface CompareViewProps {
  identity: UserIdentity | null;
  inspections: InspectionSummary[];
  onOpenAuth: () => void;
}

function CompareColumn({ record, label }: { record: InspectionDetailRecord | null; label: string }) {
  const [imgUrl, setImgUrl] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let url: string | null = null;
    setImgUrl(null);
    if (!record) return undefined;
    fetchBlob(`/api/v1/inspections/${encodeURIComponent(record.inspection_id)}/image`)
      .then((blob) => {
        if (cancelled) return;
        url = URL.createObjectURL(blob);
        setImgUrl(url);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [record?.inspection_id]);

  if (!record) {
    return (
      <div className="sub-card">
        <h4>{label}</h4>
        <p className="muted">Select an inspection above to compare.</p>
      </div>
    );
  }

  const report = record.report;
  const prov = report?.provenance as Record<string, unknown> | undefined;
  const dims = prov?.width && prov?.height ? `${prov.width}×${prov.height}` : "—";
  const stages = report?.stages ?? [];
  const totalMs =
    report?.total_duration_ms ??
    stages.reduce((sum, s) => sum + Number(s.duration_ms ?? 0), 0);

  return (
    <div className="sub-card">
      <h4>
        <span>{label}: <code className="mono">{record.inspection_id.slice(0, 10)}…</code></span>
        <StatusBadge label={record.status} />
      </h4>
      <div className="compare-image-box">
        {imgUrl ? (
          <img src={imgUrl} alt={`Inspection ${record.inspection_id}`} />
        ) : (
          <span className="muted" style={{ fontSize: 12 }}>Loading image…</span>
        )}
      </div>
      <dl className="kv-grid">
        <dt>Source file</dt>
        <dd>{record.source_filename}</dd>
        <dt>Pipeline</dt>
        <dd className="mono">{record.config_id}</dd>
        <dt>Dimensions</dt>
        <dd className="mono">{dims}</dd>
        <dt>Quality gate</dt>
        <dd><StatusBadge label={report?.quality?.status ?? "NOT REPORTED"} /></dd>
        <dt>Total time</dt>
        <dd className="mono">{totalMs > 0 ? `${totalMs.toFixed(1)} ms` : "—"}</dd>
        <dt>Warnings</dt>
        <dd>{report?.warnings?.length ?? 0}</dd>
        <dt>Detected cells</dt>
        <dd>{report?.cells ? report.cells.length : "N/A"}</dd>
        <dt>Power loss</dt>
        <dd>NOT_ESTIMABLE</dd>
      </dl>
    </div>
  );
}

export function CompareView({ identity, inspections, onOpenAuth }: CompareViewProps) {
  const [leftId, setLeftId] = useState("");
  const [rightId, setRightId] = useState("");
  const [leftRec, setLeftRec] = useState<InspectionDetailRecord | null>(null);
  const [rightRec, setRightRec] = useState<InspectionDetailRecord | null>(null);

  useEffect(() => {
    if (!leftId && inspections[0]) setLeftId(inspections[0].inspection_id);
    if (!rightId && inspections[1]) setRightId(inspections[1].inspection_id);
  }, [inspections, leftId, rightId]);

  useEffect(() => {
    if (!leftId || !identity) { setLeftRec(null); return; }
    fetchInspection(leftId).then(setLeftRec).catch(() => setLeftRec(null));
  }, [leftId, identity]);

  useEffect(() => {
    if (!rightId || !identity) { setRightRec(null); return; }
    fetchInspection(rightId).then(setRightRec).catch(() => setRightRec(null));
  }, [rightId, identity]);

  const comparableMismatch =
    leftRec &&
    rightRec &&
    (leftRec.config_id !== rightRec.config_id ||
      (leftRec.report?.provenance as Record<string, unknown> | undefined)?.width !==
        (rightRec.report?.provenance as Record<string, unknown> | undefined)?.width ||
      (leftRec.report?.provenance as Record<string, unknown> | undefined)?.height !==
        (rightRec.report?.provenance as Record<string, unknown> | undefined)?.height);

  return (
    <div>
      <section className="hero">
        <div>
          <p className="eyebrow">COMPARATIVE REVIEW · FR-017</p>
          <h1>Compare inspections</h1>
          <p className="muted">
            Side-by-side comparison guarded by pipeline and image-dimension comparability checks.
          </p>
        </div>
      </section>

      <section className="panel">
        {!identity ? (
          <EvidenceStateBanner tone="warn" title="Authentication Required">
            Sign in with an API bearer token to compare stored inspections.
            <div style={{ marginTop: 10 }}>
              <button type="button" className="btn btn-sm" onClick={onOpenAuth}>Enter API token</button>
            </div>
          </EvidenceStateBanner>
        ) : inspections.length < 2 ? (
          <EvidenceStateBanner tone="neutral" title="Need At Least Two Inspections">
            Submit at least two EL images in the Inspections workspace to run a side-by-side comparison.
          </EvidenceStateBanner>
        ) : (
          <>
            <div className="compare-grid" style={{ marginTop: 0, marginBottom: 14 }}>
              <div>
                <label className="field-label" htmlFor="compare-left" style={{ marginTop: 0 }}>Inspection A</label>
                <select id="compare-left" className="select" value={leftId} onChange={(e) => setLeftId(e.target.value)}>
                  {inspections.map((i) => (
                    <option key={i.inspection_id} value={i.inspection_id}>
                      {i.inspection_id.slice(0, 10)}… · {i.source_filename} ({i.config_id})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="field-label" htmlFor="compare-right" style={{ marginTop: 0 }}>Inspection B</label>
                <select id="compare-right" className="select" value={rightId} onChange={(e) => setRightId(e.target.value)}>
                  {inspections.map((i) => (
                    <option key={i.inspection_id} value={i.inspection_id}>
                      {i.inspection_id.slice(0, 10)}… · {i.source_filename} ({i.config_id})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {comparableMismatch && (
              <EvidenceStateBanner tone="warn" title="Comparability Warning (FR-017)">
                These inspections use different imaging pipelines or image dimensions. Direct visual/metric comparisons may be misleading.
              </EvidenceStateBanner>
            )}

            <div className="compare-grid">
              <CompareColumn record={leftRec} label="A" />
              <CompareColumn record={rightRec} label="B" />
            </div>
          </>
        )}
      </section>
    </div>
  );
}
