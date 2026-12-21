import { useMemo, useRef, useState, type DragEvent, type FormEvent } from "react";
import { RefreshCw, UploadCloud } from "lucide-react";
import { fetchInspection, openInspectionSocket, submitInspection } from "../api/client";
import type {
  InspectionDetailRecord,
  InspectionSummary,
  UserIdentity,
} from "../types/wameed";
import { InspectionDetail } from "./InspectionDetail";
import { EvidenceStateBanner, StatusBadge } from "./StatusBadge";

interface InspectionsViewProps {
  identity: UserIdentity | null;
  configs: string[];
  inspections: InspectionSummary[];
  loadingList: boolean;
  listError: string | null;
  onRefresh: () => Promise<void>;
  onOpenAuth: () => void;
}

const CONFIG_LABELS: Record<string, string> = {
  elpv: "ELPV · cell-level",
  supsi: "SUPSI · cell-level",
  mock_module: "Full module · 2×3",
};

function formatDate(value?: string | null): string {
  if (!value) return "—";
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? value : d.toLocaleString();
}

export function InspectionsView({
  identity,
  configs,
  inspections,
  loadingList,
  listError,
  onRefresh,
  onOpenAuth,
}: InspectionsViewProps) {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [selectedConfig, setSelectedConfig] = useState<string>("elpv");
  const [dragActive, setDragActive] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [uploadMsg, setUploadMsg] = useState<{ text: string; error?: boolean } | null>(null);

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [selectedInspection, setSelectedInspection] = useState<InspectionDetailRecord | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);

  const activeSocketRef = useRef<WebSocket | null>(null);
  const effectiveConfig = configs.includes(selectedConfig) ? selectedConfig : (configs[0] ?? "elpv");
  const canUpload = Boolean(identity?.permissions.can_upload);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return inspections.filter((item) => {
      if (statusFilter !== "ALL" && item.status !== statusFilter) return false;
      if (!q) return true;
      return (
        item.inspection_id.toLowerCase().includes(q) ||
        item.source_filename.toLowerCase().includes(q) ||
        item.config_id.toLowerCase().includes(q)
      );
    });
  }, [inspections, search, statusFilter]);

  const countComplete = inspections.filter((i) => i.status === "COMPLETE").length;
  const countReview = inspections.filter((i) => i.status === "PARTIAL").length;
  const countFailed = inspections.filter((i) => i.status === "FAILED").length;

  async function openDetail(id: string) {
    setDetailError(null);
    try {
      const record = await fetchInspection(id);
      setSelectedInspection(record);
    } catch (err) {
      setDetailError(err instanceof Error ? err.message : "Failed to load inspection detail");
    }
  }

  function handleDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    setDragActive(false);
    const file = event.dataTransfer.files?.[0];
    if (file) setSelectedFile(file);
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!identity) {
      onOpenAuth();
      return;
    }
    if (!selectedFile) return;
    setSubmitting(true);
    setUploadMsg({ text: "Uploading source image and queueing pipeline…" });
    try {
      const res = await submitInspection(selectedFile, effectiveConfig);
      setUploadMsg({ text: `Queued inspection ${res.inspection_id.slice(0, 12)}…` });
      setSelectedFile(null);
      await onRefresh();
      await openDetail(res.inspection_id);

      activeSocketRef.current?.close();
      activeSocketRef.current = openInspectionSocket(res.inspection_id, async () => {
        try {
          await onRefresh();
          const latest = await fetchInspection(res.inspection_id);
          setSelectedInspection(latest);
          if (["COMPLETE", "PARTIAL", "FAILED"].includes(latest.status)) {
            activeSocketRef.current?.close();
            setUploadMsg({ text: `Inspection ${res.inspection_id.slice(0, 12)} finished: ${latest.status}` });
          }
        } catch {
          activeSocketRef.current?.close();
        }
      });
    } catch (err) {
      setUploadMsg({
        text: err instanceof Error ? err.message : "Upload failed",
        error: true,
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div>
      <section className="hero">
        <div>
          <p className="eyebrow">ELECTROLUMINESCENCE DIAGNOSTICS · P4–P13</p>
          <h1>Inspection workspace</h1>
          <p className="muted">
            Inspect raw EL captures, overlay evidence layers, review quality &amp; engineering outputs, and export traceable reports.
          </p>
        </div>
        <div className="hero-note">
          <div className="hero-note-title">Evidence-first workflow</div>
          <small>Predictions are not measured watts. Uncalibrated values remain explicitly marked.</small>
        </div>
      </section>

      <div className="inspections-grid">
        <aside className="panel">
          <div className="section-head">
            <div>
              <p className="eyebrow">01 / INTAKE</p>
              <h2>Start an inspection</h2>
            </div>
            <StatusBadge label={canUpload ? "OPERATOR+" : identity ? "READ ONLY" : "AUTH REQUIRED"} tone={canUpload ? "ok" : "warn"} />
          </div>

          {!identity ? (
            <EvidenceStateBanner tone="warn" title="Sign in with API Token">
              Connect a bearer token to view inspections or upload EL images.
              <div style={{ marginTop: 10 }}>
                <button type="button" className="btn btn-sm" onClick={onOpenAuth}>Enter API token</button>
              </div>
            </EvidenceStateBanner>
          ) : !canUpload ? (
            <EvidenceStateBanner tone="neutral" title="Viewer Role — Read Only">
              Your current role (<code>{identity.role}</code>) can inspect records and download reports, but cannot upload images.
            </EvidenceStateBanner>
          ) : (
            <form onSubmit={handleSubmit}>
              <label
                htmlFor="el-image-upload"
                className={`dropzone ${dragActive ? "dragover" : ""}`}
                onDragOver={(e) => { e.preventDefault(); setDragActive(true); }}
                onDragLeave={() => setDragActive(false)}
                onDrop={handleDrop}
              >
                <UploadCloud size={26} color="var(--accent)" />
                <strong>Choose or drop an EL image</strong>
                <small>PNG, JPEG, TIFF, BMP · up to 20 MB</small>
                <span className="file-name">{selectedFile ? selectedFile.name : "No file selected"}</span>
              </label>
              <input
                id="el-image-upload"
                className="sr-only"
                type="file"
                accept=".png,.jpg,.jpeg,.tif,.tiff,.bmp"
                onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
              />

              <label className="field-label" htmlFor="pipeline-config">
                Imaging pipeline (allowlisted from API)
              </label>
              <select
                id="pipeline-config"
                className="select"
                value={effectiveConfig}
                onChange={(e) => setSelectedConfig(e.target.value)}
              >
                {(configs.length > 0 ? configs : ["elpv", "supsi", "mock_module"]).map((cfg) => (
                  <option key={cfg} value={cfg}>
                    {CONFIG_LABELS[cfg] ?? cfg}
                  </option>
                ))}
              </select>

              <button type="submit" className="btn btn-primary" style={{ marginTop: 14 }} disabled={submitting || !selectedFile}>
                {submitting ? "Queueing…" : "Submit inspection →"}
              </button>
              <p className="muted" style={{ fontSize: 11, marginTop: 10 }}>
                Original bytes are SHA-256 hashed and stored before processing runs.
              </p>
            </form>
          )}
          {uploadMsg && (
            <div className={`inline-msg ${uploadMsg.error ? "error" : ""}`} aria-live="polite">
              {uploadMsg.text}
            </div>
          )}
        </aside>

        <section className="panel">
          <div className="section-head">
            <div>
              <p className="eyebrow">WORK QUEUE</p>
              <h2>Recent inspections</h2>
            </div>
            <button type="button" className="btn btn-quiet btn-sm" onClick={() => onRefresh()} disabled={loadingList}>
              <RefreshCw size={13} /> {loadingList ? "Loading…" : "Refresh"}
            </button>
          </div>

          <div className="stats-row">
            <div className="stat-card">
              <span className="stat-value">{identity ? inspections.length : "—"}</span>
              <span className="stat-label">Total</span>
            </div>
            <div className="stat-card">
              <span className="stat-value" style={{ color: "var(--ok)" }}>{identity ? countComplete : "—"}</span>
              <span className="stat-label">Complete</span>
            </div>
            <div className="stat-card">
              <span className="stat-value" style={{ color: "var(--warn)" }}>{identity ? countReview : "—"}</span>
              <span className="stat-label">Needs Review</span>
            </div>
            <div className="stat-card">
              <span className="stat-value" style={{ color: "var(--bad)" }}>{identity ? countFailed : "—"}</span>
              <span className="stat-label">Failed</span>
            </div>
          </div>

          <div className="filter-bar">
            <input
              type="search"
              className="input"
              placeholder="Search by ID, filename, or pipeline…"
              aria-label="Search inspections"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <select
              className="select"
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="ALL">All statuses</option>
              <option value="COMPLETE">COMPLETE</option>
              <option value="PARTIAL">PARTIAL</option>
              <option value="FAILED">FAILED</option>
              <option value="PROCESSING">PROCESSING</option>
              <option value="RECEIVED">RECEIVED</option>
            </select>
          </div>

          {listError && <div className="inline-msg error" style={{ marginBottom: 10 }}>{listError}</div>}

          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Inspection</th>
                  <th>Source File</th>
                  <th>Pipeline</th>
                  <th>Status</th>
                  <th>Created</th>
                </tr>
              </thead>
              <tbody>
                {!identity ? (
                  <tr>
                    <td colSpan={5} className="empty-cell">
                      Connect an API bearer token to load inspections.
                    </td>
                  </tr>
                ) : filtered.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="empty-cell">
                      {inspections.length === 0
                        ? "No inspections yet. Upload an EL image to start."
                        : "No inspections match your current filter."}
                    </td>
                  </tr>
                ) : (
                  filtered.map((item) => (
                    <tr
                      key={item.inspection_id}
                      className={`clickable ${selectedInspection?.inspection_id === item.inspection_id ? "selected" : ""}`}
                      onClick={() => openDetail(item.inspection_id)}
                    >
                      <td className="mono" style={{ color: "var(--accent)", fontSize: 11 }}>
                        {item.inspection_id.slice(0, 12)}…
                      </td>
                      <td style={{ maxWidth: 200, overflowWrap: "anywhere" }}>{item.source_filename}</td>
                      <td className="mono" style={{ fontSize: 11 }}>{item.config_id}</td>
                      <td><StatusBadge label={item.status} /></td>
                      <td style={{ fontSize: 11, whiteSpace: "nowrap" }}>{formatDate(item.created_utc)}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
          {detailError && <div className="inline-msg error">{detailError}</div>}
        </section>
      </div>

      {selectedInspection && (
        <InspectionDetail
          inspection={selectedInspection}
          identity={identity}
          onClose={() => setSelectedInspection(null)}
        />
      )}
    </div>
  );
}
