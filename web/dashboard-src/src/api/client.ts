import type {
  ArtifactKind,
  ArtifactRecord,
  AuditEvent,
  AuditVerifyResult,
  HealthResponse,
  InspectionDetailRecord,
  InspectionSummary,
  SystemGatesResponse,
  UserIdentity,
} from "../types/wameed";

const TOKEN_STORAGE_KEY = "wameed_api_token";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
    this.name = "ApiError";
  }
}

export function getStoredToken(): string {
  try {
    return sessionStorage.getItem(TOKEN_STORAGE_KEY) || "";
  } catch {
    return "";
  }
}

export function setStoredToken(token: string): void {
  try {
    const trimmed = token.trim();
    if (trimmed) {
      sessionStorage.setItem(TOKEN_STORAGE_KEY, trimmed);
    } else {
      sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // sessionStorage may be unavailable in restricted contexts
  }
}

async function apiRequest(path: string, options: RequestInit = {}, auth = true): Promise<Response> {
  const headers = new Headers(options.headers || {});
  if (auth) {
    const token = getStoredToken();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
  }
  const response = await fetch(path, { ...options, headers });
  if (!response.ok) {
    let detail = response.statusText || "Request failed";
    try {
      const payload = (await response.json()) as { detail?: unknown };
      if (typeof payload.detail === "string" && payload.detail) {
        detail = payload.detail;
      }
    } catch {
      // ignore non-JSON error body
    }
    throw new ApiError(response.status, detail);
  }
  return response;
}

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await apiRequest("/health", {}, false);
  return (await res.json()) as HealthResponse;
}

export async function fetchMe(): Promise<UserIdentity> {
  const res = await apiRequest("/api/v1/me");
  return (await res.json()) as UserIdentity;
}

export async function fetchConfigs(): Promise<string[]> {
  const res = await apiRequest("/api/v1/configs");
  const data = (await res.json()) as { configs?: string[] };
  return data.configs || [];
}

export async function fetchInspections(limit = 100, offset = 0): Promise<InspectionSummary[]> {
  const res = await apiRequest(`/api/v1/inspections?limit=${limit}&offset=${offset}`);
  const data = (await res.json()) as { items?: InspectionSummary[] };
  return data.items || [];
}

export async function fetchInspection(id: string): Promise<InspectionDetailRecord> {
  const res = await apiRequest(`/api/v1/inspections/${encodeURIComponent(id)}`);
  return (await res.json()) as InspectionDetailRecord;
}

export async function submitInspection(file: File, configId: string): Promise<{ inspection_id: string; status: string }> {
  const form = new FormData();
  form.append("image", file);
  form.append("config_id", configId);
  const res = await apiRequest("/api/v1/inspections", { method: "POST", body: form });
  return (await res.json()) as { inspection_id: string; status: string };
}

export async function fetchArtifacts(inspectionId: string): Promise<ArtifactRecord[]> {
  const res = await apiRequest(`/api/v1/inspections/${encodeURIComponent(inspectionId)}/artifacts`);
  const data = (await res.json()) as { items?: ArtifactRecord[] };
  return data.items || [];
}

export async function attachArtifact(
  inspectionId: string,
  kind: ArtifactKind,
  file: File,
): Promise<ArtifactRecord> {
  const form = new FormData();
  form.append("kind", kind);
  form.append("file", file);
  const res = await apiRequest(
    `/api/v1/inspections/${encodeURIComponent(inspectionId)}/artifacts`,
    { method: "POST", body: form },
  );
  return (await res.json()) as ArtifactRecord;
}

export async function fetchEvents(inspectionId: string, afterSequence = 0): Promise<AuditEvent[]> {
  const res = await apiRequest(
    `/api/v1/inspections/${encodeURIComponent(inspectionId)}/events?after_sequence=${afterSequence}`,
  );
  const data = (await res.json()) as { items?: AuditEvent[] };
  return data.items || [];
}

export async function fetchBlob(path: string): Promise<Blob> {
  const res = await apiRequest(path);
  return await res.blob();
}

export async function downloadAuthenticated(path: string, filename: string): Promise<void> {
  const blob = await fetchBlob(path);
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function fetchSystemGates(): Promise<SystemGatesResponse> {
  const res = await apiRequest("/api/v1/system/gates");
  return (await res.json()) as SystemGatesResponse;
}

export async function verifyAuditChain(): Promise<AuditVerifyResult> {
  const res = await apiRequest("/api/v1/audit/verify");
  return (await res.json()) as AuditVerifyResult;
}

export function openInspectionSocket(
  inspectionId: string,
  onEvent: (payload: Record<string, unknown>) => void,
  onClose?: () => void,
): WebSocket | null {
  const token = getStoredToken();
  if (!token) return null;
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  const socket = new WebSocket(
    `${protocol}//${window.location.host}/ws/inspections/${encodeURIComponent(inspectionId)}`,
  );
  socket.onopen = () => {
    socket.send(JSON.stringify({ token }));
  };
  socket.onmessage = (event) => {
    try {
      const data = JSON.parse(String(event.data)) as Record<string, unknown>;
      onEvent(data);
    } catch {
      // ignore malformed event frames
    }
  };
  socket.onerror = () => {
    socket.close();
  };
  if (onClose) {
    socket.onclose = onClose;
  }
  return socket;
}
