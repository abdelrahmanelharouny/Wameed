export type ApiRole = "viewer" | "operator" | "admin";

export interface UserPermissions {
  can_view: boolean;
  can_upload: boolean;
  can_attach_artifacts: boolean;
  can_verify_audit: boolean;
}

export interface UserIdentity {
  actor: string;
  role: ApiRole;
  permissions: UserPermissions;
}

export interface HealthResponse {
  status: string;
  service: string;
  api_version: string;
}

export interface StageRecord {
  name: string;
  status: "ok" | "skipped" | "error" | string;
  params?: Record<string, unknown>;
  duration_ms?: number | null;
  outputs?: Record<string, unknown>;
  notes?: string[];
  error?: string | null;
  error_code?: string | null;
  error_severity?: string | null;
}

export interface QualityBlock {
  status?: "PASS" | "WARN" | "RETAKE" | "UNSUPPORTED_INPUT" | string;
  reasons?: string[];
  metrics?: Record<string, unknown>;
  threshold_source?: string;
}

export interface CellRecord {
  row?: number;
  col?: number;
  index?: number;
  cell_id?: string;
  bbox?: [number, number, number, number] | number[];
  x?: number;
  y?: number;
  w?: number;
  h?: number;
  width?: number;
  height?: number;
  [key: string]: unknown;
}

export interface ClassificationBlock {
  model_version?: string;
  checkpoint_sha256?: string;
  severity_proxy?: number | string;
  severity_label?: string;
  confidence?: number;
  uncertain?: boolean;
  probabilities?: Record<string, number>;
  calibration?: {
    temperature?: number;
    ece?: number;
    brier?: number;
  };
}

export interface DetectionBox {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  class_name: string;
  score: number;
}

export interface DetectionBlock {
  model_version?: string;
  checkpoint_sha256?: string;
  boxes?: DetectionBox[];
}

export interface SegmentationBlock {
  model_version?: string;
  checkpoint_sha256?: string;
  threshold?: number;
  coverage_ratio?: number;
  artifact_id?: string;
  summary?: string;
}

export interface GeometryBlock {
  calibrated?: boolean;
  units?: "mm" | "px" | string;
  scale_mm_per_px?: number;
  check_point_error_mm?: number;
  metrics?: Array<{ name: string; value: number | string; unit?: string }>;
}

export interface ElectricalDiagnosticsBlock {
  electrical_state?: "NOT_MEASURED" | "EVIDENCE_ATTACHED_UNVALIDATED" | "MEASURED" | string;
  topology_summary?: Record<string, unknown>;
  interruptions?: Array<Record<string, unknown>>;
  power_loss?: {
    status?: "NOT_ESTIMABLE" | "ESTIMATED" | string;
    estimated_loss_pct?: number;
    estimated_watts?: number;
    uncertainty?: string;
    calibration_metadata?: Record<string, unknown>;
  };
}

export interface InferenceMetaBlock {
  backend?: string;
  device?: string;
  model_id?: string;
  checkpoint_sha256?: string;
  p50_ms?: number;
  p95_ms?: number;
  p99_ms?: number;
}

export interface ProcessingReport {
  report_schema_version?: string;
  image_id?: string;
  status?: "complete" | "partial" | "failed" | string;
  completion_state?: string;
  needs_review?: boolean;
  provenance?: Record<string, unknown>;
  quality?: QualityBlock;
  stages?: StageRecord[];
  warnings?: string[];
  cells?: CellRecord[];
  structures?: Record<string, unknown>;
  features?: Record<string, unknown>;
  rectification?: Record<string, unknown>;
  error_summary?: Array<Record<string, unknown>>;
  partial_results?: {
    invalidated_outputs?: string[];
    degraded_notes?: string[];
  };
  total_duration_ms?: number | null;
  started_utc?: string;
  // Additive optional Phase 5–12 blocks
  classification?: ClassificationBlock | null;
  detection?: DetectionBlock | null;
  segmentation?: SegmentationBlock | null;
  geometry?: GeometryBlock | null;
  electrical_diagnostics?: ElectricalDiagnosticsBlock | null;
  inference_meta?: InferenceMetaBlock | null;
}

export interface InspectionSummary {
  inspection_id: string;
  status: "RECEIVED" | "PROCESSING" | "COMPLETE" | "PARTIAL" | "FAILED" | string;
  created_utc: string;
  updated_utc: string;
  source_filename: string;
  source_sha256: string;
  config_id: string;
  error?: string | null;
  actor: string;
}

export interface InspectionDetailRecord extends InspectionSummary {
  report: ProcessingReport | null;
}

export type ArtifactKind = "overlay" | "mask" | "electrical_evidence" | "attachment";

export interface ArtifactRecord {
  artifact_id: string;
  inspection_id: string;
  kind: ArtifactKind | string;
  filename: string;
  content_type: string;
  sha256: string;
  created_utc: string;
  actor: string;
}

export interface AuditEvent {
  sequence: number;
  event_id: string;
  timestamp_utc: string;
  inspection_id: string | null;
  actor: string;
  role: string;
  event_type: string;
  details: Record<string, unknown>;
  previous_hash: string;
  event_hash: string;
}

export interface AuditVerifyResult {
  valid: boolean;
  events_checked: number;
  failed_sequence: number | null;
  reason?: string;
}

export interface PhaseItem {
  id: number;
  title: string;
  category: "offline_foundation" | "inspection_pipeline" | "governance_ops" | string;
  software_status: string;
  acceptance_status: string;
  dashboard_surface: string;
}

export interface GateSummary {
  status: "PASS" | "READY_FOR_RELEASE" | "BLOCKED" | "UNAVAILABLE" | string;
  schema_version: string;
  blockers: string[];
  warnings: string[];
  interpretation: string;
  source_template: string;
  manifest_sha256?: string | null;
}

export interface InferenceProbe {
  python_version: string;
  platform: string;
  onnxruntime_installed: boolean;
  onnxruntime_version: string | null;
  torch_installed: boolean;
  torch_version: string | null;
  cuda_available: boolean;
  active_checkpoint: string | null;
  device_acceptance_status: string;
  note: string;
}

export interface SystemGatesResponse {
  schema_version: string;
  phase_count: number;
  phases: PhaseItem[];
  inference: InferenceProbe;
  pilot_gate: GateSummary;
  release_gate: GateSummary;
}

export type WorkspaceKey = "inspections" | "compare" | "system" | "audit";
