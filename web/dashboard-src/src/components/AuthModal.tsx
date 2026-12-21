import { useState, type FormEvent } from "react";
import { KeyRound, LogOut, ShieldCheck, X } from "lucide-react";
import type { UserIdentity } from "../types/wameed";

interface AuthModalProps {
  open: boolean;
  identity: UserIdentity | null;
  hasToken: boolean;
  onClose: () => void;
  onConnect: (token: string) => Promise<void>;
  onDisconnect: () => void;
}

export function AuthModal({
  open,
  identity,
  hasToken,
  onClose,
  onConnect,
  onDisconnect,
}: AuthModalProps) {
  const [tokenInput, setTokenInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const value = tokenInput.trim();
    if (!value) {
      setError("Paste a bearer API token (minimum 16 characters).");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await onConnect(value);
      setTokenInput("");
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to verify token");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="auth-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal-card">
        <div className="section-head" style={{ marginBottom: 12 }}>
          <div>
            <p className="eyebrow">SESSION ACCESS</p>
            <h2 id="auth-modal-title" style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <KeyRound size={18} /> API Bearer Token
            </h2>
          </div>
          <button type="button" className="btn btn-quiet btn-sm" onClick={onClose} aria-label="Close modal">
            <X size={15} />
          </button>
        </div>

        <p className="muted" style={{ marginBottom: 12 }}>
          Tokens are kept only in this browser tab&apos;s <code>sessionStorage</code> and never persisted in SQLite or logged by the dashboard.
        </p>

        {identity && (
          <div className="sub-card" style={{ marginBottom: 14 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 7, fontSize: 12 }}>
                <ShieldCheck size={15} color="#88dfc4" /> Connected as <code className="mono">{identity.actor}</code>
              </span>
              <span className={`role-pill ${identity.role}`}>{identity.role}</span>
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 10, fontSize: 11, color: "var(--text-muted)" }}>
              <span>View: {identity.permissions.can_view ? "Yes" : "No"}</span>
              <span>·</span>
              <span>Upload: {identity.permissions.can_upload ? "Yes" : "No"}</span>
              <span>·</span>
              <span>Artifacts: {identity.permissions.can_attach_artifacts ? "Yes" : "No"}</span>
              <span>·</span>
              <span>Audit Verify: {identity.permissions.can_verify_audit ? "Yes" : "No"}</span>
            </div>
          </div>
        )}

        <form onSubmit={handleSubmit}>
          <label className="field-label" htmlFor="api-token-input">
            {identity ? "Switch bearer token" : "Enter bearer token"}
          </label>
          <input
            id="api-token-input"
            className="input mono"
            type="password"
            autoComplete="off"
            placeholder="Paste token from WAMEED_API_TOKENS"
            value={tokenInput}
            onChange={(e) => setTokenInput(e.target.value)}
            autoFocus
          />
          {error && <div className="inline-msg error">{error}</div>}
          <div className="modal-actions">
            {hasToken && (
              <button
                type="button"
                className="btn btn-danger"
                onClick={() => {
                  onDisconnect();
                  setError(null);
                  setTokenInput("");
                }}
              >
                <LogOut size={14} /> Disconnect
              </button>
            )}
            <button type="button" className="btn btn-quiet" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="btn" style={{ background: "var(--accent)", color: "var(--accent-ink)", border: 0 }} disabled={busy}>
              {busy ? "Verifying…" : "Verify & Connect"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
