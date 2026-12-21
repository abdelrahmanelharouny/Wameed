import { useState } from "react";
import { KeyRound, ShieldCheck } from "lucide-react";
import { verifyAuditChain } from "../api/client";
import type { AuditVerifyResult, UserIdentity } from "../types/wameed";
import { EvidenceStateBanner, StatusBadge } from "./StatusBadge";

interface AuditAccessViewProps {
  identity: UserIdentity | null;
  onOpenAuth: () => void;
}

export function AuditAccessView({ identity, onOpenAuth }: AuditAccessViewProps) {
  const [result, setResult] = useState<AuditVerifyResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleVerify() {
    setBusy(true);
    setError(null);
    try {
      const res = await verifyAuditChain();
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Audit verification failed");
      setResult(null);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <section className="hero">
        <div>
          <p className="eyebrow">SECURITY &amp; TRACEABILITY · P13</p>
          <h1>Audit &amp; Access</h1>
          <p className="muted">
            Inspect active role permissions and verify SQLite SHA-256 hash-chain integrity.
          </p>
        </div>
      </section>

      <div className="inspections-grid">
        <section className="panel">
          <div className="section-head">
            <div>
              <p className="eyebrow">CURRENT SESSION</p>
              <h2>Identity &amp; RBAC</h2>
            </div>
            <button type="button" className="btn btn-sm btn-quiet" onClick={onOpenAuth}>
              <KeyRound size={13} /> Manage token
            </button>
          </div>
          {!identity ? (
            <EvidenceStateBanner tone="warn" title="Not Authenticated">
              No bearer token is active in this browser session.
            </EvidenceStateBanner>
          ) : (
            <dl className="kv-grid">
              <dt>Actor</dt>
              <dd className="mono">{identity.actor}</dd>
              <dt>Role</dt>
              <dd><span className={`role-pill ${identity.role}`}>{identity.role}</span></dd>
              <dt>View records</dt>
              <dd><StatusBadge label={identity.permissions.can_view ? "ALLOWED" : "DENIED"} tone={identity.permissions.can_view ? "ok" : "bad"} /></dd>
              <dt>Upload &amp; attach</dt>
              <dd><StatusBadge label={identity.permissions.can_upload ? "ALLOWED" : "DENIED"} tone={identity.permissions.can_upload ? "ok" : "neutral"} /></dd>
              <dt>Verify audit chain</dt>
              <dd><StatusBadge label={identity.permissions.can_verify_audit ? "ALLOWED" : "ADMIN ONLY"} tone={identity.permissions.can_verify_audit ? "ok" : "warn"} /></dd>
            </dl>
          )}
        </section>

        <section className="panel">
          <div className="section-head">
            <div>
              <p className="eyebrow">TAMPER DETECTION</p>
              <h2>Audit Hash-Chain Verification</h2>
            </div>
            <button
              type="button"
              className="btn"
              disabled={!identity?.permissions.can_verify_audit || busy}
              onClick={handleVerify}
            >
              <ShieldCheck size={15} /> {busy ? "Verifying…" : "Verify chain"}
            </button>
          </div>

          {!identity?.permissions.can_verify_audit && (
            <EvidenceStateBanner tone="warn" title="Admin Role Required">
              Only tokens mapped to <code>admin</code> can call <code>GET /api/v1/audit/verify</code>.
            </EvidenceStateBanner>
          )}

          {error && <div className="inline-msg error">{error}</div>}

          {result && (
            <div style={{ marginTop: 12 }}>
              <EvidenceStateBanner
                tone={result.valid ? "ok" : "bad"}
                title={result.valid ? "Audit Chain Valid" : "Audit Chain Tampering Detected"}
              >
                Events checked: <strong className="mono">{result.events_checked}</strong>
                {result.failed_sequence != null ? ` · Failed sequence: ${result.failed_sequence}` : ""}
                {result.reason ? ` · Reason: ${result.reason}` : ""}
              </EvidenceStateBanner>
            </div>
          )}

          <p className="muted" style={{ fontSize: 12, marginTop: 14 }}>
            Note: A valid SHA-256 hash chain detects edits, removals, or reordering inside SQLite, but is not a digital signature against a privileged host administrator rewriting the entire database. Keep off-host backups for production deployments.
          </p>
        </section>
      </div>
    </div>
  );
}
