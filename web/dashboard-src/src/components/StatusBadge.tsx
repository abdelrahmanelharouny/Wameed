import type { ReactNode } from "react";
import { AlertTriangle, CheckCircle2, Info, XCircle } from "lucide-react";

export type Tone = "ok" | "info" | "warn" | "bad" | "neutral";

export function toneForStatus(value?: string | null): Tone {
  const s = String(value || "").toUpperCase().replace(/[\s-]+/g, "_");
  if (["COMPLETE"].includes(s)) {
    return "info";
  }
  if (["PASS", "OK", "ACTIVE_IN_API", "DELIVERED", "READY_FOR_RELEASE", "MEASURED", "VALID", "ESTIMATED"].includes(s)) {
    return "ok";
  }
  if (["PARTIAL", "WARN", "PENDING", "NOT_MEASURED", "UNCERTAIN", "CALIBRATION_GATED", "HARDWARE_GATED", "LOCAL_DATA_GATED", "EMPIRICAL_PENDING", "EVIDENCE_ATTACHED_UNVALIDATED", "PROCESSING", "RECEIVED"].includes(s)) {
    return "warn";
  }
  if (["FAILED", "ERROR", "BLOCKED", "BLOCKED_NO_CHECKPOINT", "RETAKE", "UNSUPPORTED_INPUT", "INVALID"].includes(s)) {
    return "bad";
  }
  return "neutral";
}

export function StatusBadge({ label, tone }: { label: string; tone?: Tone }) {
  const resolved = tone ?? toneForStatus(label);
  return <span className={`badge ${resolved === "neutral" ? "" : resolved}`}>{label}</span>;
}

export function EvidenceStateBanner({
  tone,
  title,
  children,
}: {
  tone: Tone;
  title: string;
  children: ReactNode;
}) {
  const Icon =
    tone === "ok"
      ? CheckCircle2
      : tone === "warn"
      ? AlertTriangle
      : tone === "bad"
      ? XCircle
      : Info;
  return (
    <div className={`evidence-banner ${tone === "neutral" ? "" : tone}`}>
      <Icon size={17} style={{ flexShrink: 0, marginTop: 2 }} />
      <div>
        <strong>{title}</strong>
        <span className="banner-body">{children}</span>
      </div>
    </div>
  );
}
