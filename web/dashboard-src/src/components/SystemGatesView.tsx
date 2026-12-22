import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { fetchSystemGates } from "../api/client";
import type { SystemGatesResponse, UserIdentity } from "../types/wameed";
import { EvidenceStateBanner, StatusBadge } from "./StatusBadge";

interface SystemGatesViewProps {
  identity: UserIdentity | null;
  onOpenAuth: () => void;
}

export function SystemGatesView({ identity, onOpenAuth }: SystemGatesViewProps) {
  const [data, setData] = useState<SystemGatesResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [categoryFilter, setCategoryFilter] = useState("all");

  async function load() {
    if (!identity) return;
    setLoading(true);
    setError(null);
    try {
      const result = await fetchSystemGates();
      setData(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load system gates");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, [identity?.role]);

  const filteredPhases = (data?.phases ?? []).filter(
    (p) => categoryFilter === "all" || p.category === categoryFilter,
  );

  return (
    <div>
      <section className="hero">
        <div>
          <p className="eyebrow">ENGINEERING GOVERNANCE · P0–P16</p>
          <h1>System &amp; Release Gates</h1>
          <p className="muted">
            Live read-only view of all 17 project phases, edge runtime status, Phase 15 pilot gate, and Phase 16 release validator.
          </p>
        </div>
        {identity && (
          <button type="button" className="btn btn-quiet" onClick={load} disabled={loading}>
            <RefreshCw size={14} /> {loading ? "Checking…" : "Re-evaluate gates"}
          </button>
        )}
      </section>

      {!identity ? (
        <section className="panel">
          <EvidenceStateBanner tone="warn" title="Authentication Required">
            Connect an API bearer token to inspect runtime capabilities and gate validators.
            <div style={{ marginTop: 10 }}>
              <button type="button" className="btn btn-sm" onClick={onOpenAuth}>Enter API token</button>
            </div>
          </EvidenceStateBanner>
        </section>
      ) : error ? (
        <section className="panel">
          <EvidenceStateBanner tone="bad" title="Failed to Load System Gates">{error}</EvidenceStateBanner>
        </section>
      ) : !data ? (
        <section className="panel">
          <p className="muted">Evaluating Phase 12, 15, and 16 gates…</p>
        </section>
      ) : (
        <>
          <div className="gates-summary-grid">
            <div className="panel">
              <div className="section-head" style={{ marginBottom: 10 }}>
                <div>
                  <p className="eyebrow">PHASE 12</p>
                  <h2>Edge Runtime</h2>
                </div>
                <StatusBadge label={data.inference.device_acceptance_status} />
              </div>
              <dl className="kv-grid">
                <dt>Python</dt>
                <dd className="mono">{data.inference.python_version} ({data.inference.platform})</dd>
                <dt>ONNX Runtime</dt>
                <dd className="mono">{data.inference.onnxruntime_installed ? data.inference.onnxruntime_version ?? "Installed" : "Not installed"}</dd>
                <dt>PyTorch</dt>
                <dd className="mono">{data.inference.torch_installed ? data.inference.torch_version ?? "Installed" : "Not installed"}</dd>
                <dt>CUDA GPU</dt>
                <dd>{data.inference.cuda_available ? "Available" : "False (CPU only)"}</dd>
                <dt>Checkpoint</dt>
                <dd>{data.inference.active_checkpoint ?? "None loaded"}</dd>
              </dl>
              <p className="muted" style={{ fontSize: 11, marginTop: 10 }}>{data.inference.note}</p>
            </div>

            <div className="panel">
              <div className="section-head" style={{ marginBottom: 10 }}>
                <div>
                  <p className="eyebrow">PHASE 15</p>
                  <h2>Field Pilot Gate</h2>
                </div>
                <StatusBadge label={data.pilot_gate.status} />
              </div>
              <p className="muted" style={{ fontSize: 12, marginBottom: 6 }}>
                {data.pilot_gate.interpretation}
              </p>
              <small style={{ color: "var(--text-muted)", fontSize: 11 }}>
                {data.pilot_gate.blockers.length} active blocker(s) · Template: <code className="mono">{data.pilot_gate.source_template}</code>
              </small>
              {data.pilot_gate.blockers.length > 0 && (
                <ul className="blocker-list">
                  {data.pilot_gate.blockers.slice(0, 12).map((b, i) => (
                    <li key={i}>{b}</li>
                  ))}
                  {data.pilot_gate.blockers.length > 12 && (
                    <li style={{ color: "var(--warn)" }}>
                      …and {data.pilot_gate.blockers.length - 12} more blockers
                    </li>
                  )}
                </ul>
              )}
            </div>

            <div className="panel">
              <div className="section-head" style={{ marginBottom: 10 }}>
                <div>
                  <p className="eyebrow">PHASE 16</p>
                  <h2>Release Readiness</h2>
                </div>
                <StatusBadge label={data.release_gate.status} />
              </div>
              <p className="muted" style={{ fontSize: 12, marginBottom: 6 }}>
                {data.release_gate.interpretation}
              </p>
              <small style={{ color: "var(--text-muted)", fontSize: 11 }}>
                {data.release_gate.blockers.length} active blocker(s) · Template: <code className="mono">{data.release_gate.source_template}</code>
              </small>
              {data.release_gate.blockers.length > 0 && (
                <ul className="blocker-list">
                  {data.release_gate.blockers.slice(0, 12).map((b, i) => (
                    <li key={i}>{b}</li>
                  ))}
                  {data.release_gate.blockers.length > 12 && (
                    <li style={{ color: "var(--warn)" }}>
                      …and {data.release_gate.blockers.length - 12} more blockers
                    </li>
                  )}
                </ul>
              )}
            </div>
          </div>

          <section className="panel">
            <div className="section-head" style={{ flexWrap: "wrap" }}>
              <div>
                <p className="eyebrow">ARCHITECTURE COVERAGE</p>
                <h2>All {data.phase_count} Phases (Phase 0 – Phase 16)</h2>
              </div>
              <div className="layer-toggles">
                {([
                  ["all", "All (17)"],
                  ["inspection_pipeline", "Inspection UI"],
                  ["governance_ops", "Governance & Release"],
                  ["offline_foundation", "Offline / Data"],
                ] as const).map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    className={`layer-chip ${categoryFilter === key ? "active" : ""}`}
                    onClick={() => setCategoryFilter(key)}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>

            <div className="phase-grid">
              {filteredPhases.map((phase) => (
                <article key={phase.id} className="phase-card">
                  <div className="phase-card-head">
                    <span className="phase-num">PHASE {phase.id}</span>
                    <StatusBadge label={phase.acceptance_status.replaceAll("_", " ")} />
                  </div>
                  <strong>{phase.title}</strong>
                  <small>{phase.dashboard_surface}</small>
                </article>
              ))}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
