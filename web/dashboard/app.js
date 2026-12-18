const $ = (id) => document.getElementById(id);
const objectUrls = new Set();

function token() {
  return sessionStorage.getItem("wameed_api_token") || "";
}
function setToken(value) {
  sessionStorage.setItem("wameed_api_token", value.trim());
}
async function request(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (token()) headers.set("Authorization", "Bearer " + token());
  const response = await fetch(path, { ...options, headers });
  if (!response.ok) {
    let detail = response.statusText;
    try { detail = (await response.json()).detail || detail; } catch (_) {}
    throw new Error(response.status + ": " + detail);
  }
  return response;
}
function safeText(value) {
  return String(value ?? "");
}
function escapeHtml(value) {
  return safeText(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[char]);
}
function fmtDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}
function statusPill(value) {
  const status = String(value || "UNKNOWN").toUpperCase();
  const cls = status === "COMPLETE" ? "complete" :
    status === "FAILED" ? "failed" : status === "PARTIAL" ? "partial" : "";
  return '<span class="pill ' + cls + '">' + escapeHtml(status) + "</span>";
}
function kv(rows) {
  return '<div class="kv">' + rows.map(([key, value]) =>
    "<span>" + escapeHtml(key) + "</span><span>" + escapeHtml(value ?? "—") + "</span>"
  ).join("") + "</div>";
}
function rememberObjectUrl(blob) {
  const url = URL.createObjectURL(blob);
  objectUrls.add(url);
  return url;
}
async function authenticatedImage(path, imageElement) {
  const response = await request(path);
  const url = rememberObjectUrl(await response.blob());
  imageElement.src = url;
}
async function downloadAuthenticated(path, filename) {
  const response = await request(path);
  const url = rememberObjectUrl(await response.blob());
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
}
async function checkApi() {
  try {
    const response = await fetch("/health");
    if (!response.ok) throw new Error("API unavailable");
    $("api-status").textContent = "API online";
    $("api-status").classList.add("online");
  } catch (_) {
    $("api-status").textContent = "API unavailable";
    $("api-status").classList.remove("online");
  }
}
async function loadInspections() {
  const response = await request("/api/v1/inspections?limit=100");
  const payload = await response.json();
  const items = payload.items || [];
  $("count-total").textContent = items.length;
  $("count-review").textContent = items.filter((item) => item.status === "PARTIAL").length;
  $("count-failed").textContent = items.filter((item) => item.status === "FAILED").length;
  $("inspection-rows").innerHTML = items.length ? items.map((item) => (
    '<tr data-id="' + escapeHtml(item.inspection_id) + '">' +
    '<td class="id-cell">' + escapeHtml(item.inspection_id.slice(0, 12)) + "…</td>" +
    "<td>" + escapeHtml(item.config_id) + "</td>" +
    "<td>" + statusPill(item.status) + "</td>" +
    "<td>" + escapeHtml(fmtDate(item.created_utc)) + "</td></tr>"
  )).join("") : '<tr><td colspan="4" class="empty">No inspections yet. Submit an EL image to begin.</td></tr>';
  $("inspection-rows").querySelectorAll("tr[data-id]").forEach((row) => {
    row.addEventListener("click", () => showInspection(row.dataset.id).catch(showError));
  });
}
function showError(error) {
  $("upload-message").textContent = error.message || String(error);
}
async function showInspection(id) {
  const [response, artifactsResponse] = await Promise.all([
    request("/api/v1/inspections/" + encodeURIComponent(id)),
    request("/api/v1/inspections/" + encodeURIComponent(id) + "/artifacts")
  ]);
  const item = await response.json();
  const artifacts = (await artifactsResponse.json()).items || [];
  const report = item.report || {};
  const quality = report.quality || {};
  const base = "/api/v1/inspections/" + encodeURIComponent(id);
  $("detail-panel").classList.remove("hidden");
  $("detail-title").textContent = "Inspection " + id.slice(0, 12) + "…";
  $("detail-subtitle").textContent = item.source_filename + " · " + fmtDate(item.created_utc);
  if (item.source_path) throw new Error("Server exposed an unexpected local filesystem path.");
  await authenticatedImage(base + "/image", $("source-image"));
  $("result-status").textContent = item.status;
  $("quality-status").textContent = quality.status || "NOT REPORTED";
  const stages = report.stages || [];
  const total = stages.reduce((sum, stage) => sum + Number(stage.duration_ms || 0), 0);
  $("processing-time").textContent = total ? total.toFixed(1) + " ms" : "—";
  $("quality-detail").innerHTML = report.quality ?
    kv([["Verdict", quality.status], ["Needs review", report.needs_review ? "Yes" : "No"],
        ["Reasons", (quality.reasons || []).join("; ") || "None reported"]]) :
    "No processing report is available yet.";
  const structures = report.structures || {};
  const features = report.features || {};
  $("engineering-detail").innerHTML = stages.length ?
    "<strong>Pipeline stages</strong><ul>" + stages.map((stage) =>
      "<li>" + escapeHtml(stage.name) + ": " + escapeHtml(stage.status) +
      (stage.duration_ms != null ? " · " + escapeHtml(stage.duration_ms) + " ms" : "") +
      "</li>"
    ).join("") + "</ul><strong>Image-derived summaries</strong>" +
    kv([["Detected cells", report.cells ? report.cells.length : "Not applicable"],
        ["Structure analysis", structures.mode || "Not reported"],
        ["Feature vector length", features.vector_length || "Not reported"],
        ["Warnings", (report.warnings || []).length]]) :
    "Engineering results have not been produced yet.";
  const electrical = report.electrical_diagnostics;
  $("electrical-detail").className = "result-block warning";
  $("electrical-detail").textContent = electrical ?
    "Electrical diagnostics are present in the report. Validate specimen identity, protocol, calibration, operating conditions and uncertainty before relying on any estimate." :
    artifacts.some((artifact) => artifact.kind === "electrical_evidence") ?
      "Electrical evidence is attached but remains unvalidated. It is not treated as a measurement or power-loss estimate." :
      "No independent electrical evidence is attached. Electrical continuity and power loss are not inferred from visual candidates.";
  $("provenance-detail").innerHTML = kv([
    ["Source SHA-256", item.source_sha256],
    ["Config", item.config_id],
    ["Source dimensions", report.provenance ? (report.provenance.width + " × " + report.provenance.height) : "Not reported"],
    ["Model/data metadata", report.provenance ? JSON.stringify(report.provenance).slice(0, 450) : "Not reported"]
  ]);
  const artifactList = $("artifact-list");
  artifactList.innerHTML = "";
  if (!artifacts.length) {
    artifactList.textContent = "No overlays, masks or evidence attachments.";
    artifactList.className = "artifact-list muted";
  } else {
    artifactList.className = "artifact-list";
    for (const artifact of artifacts) {
      const artifactUrl = base + "/artifacts/" + encodeURIComponent(artifact.artifact_id);
      const button = document.createElement("button");
      button.type = "button";
      button.className = "artifact-chip";
      button.textContent = artifact.kind + " · " + artifact.filename;
      button.addEventListener("click", () =>
        downloadAuthenticated(artifactUrl, artifact.filename).catch(showError));
      artifactList.appendChild(button);
      if (artifact.kind === "overlay" && artifact.content_type.startsWith("image/")) {
        const preview = document.createElement("img");
        preview.alt = "Attached overlay: " + artifact.filename;
        preview.style.maxWidth = "100%";
        preview.style.borderRadius = "8px";
        preview.style.marginTop = "8px";
        artifactList.appendChild(preview);
        authenticatedImage(artifactUrl, preview).catch(showError);
      }
    }
  }
  for (const [key, ext] of [["json-export", "json"], ["csv-export", "csv"], ["pdf-export", "pdf"]]) {
    $(key).onclick = async (event) => {
      event.preventDefault();
      try {
        await downloadAuthenticated(base + "/report." + ext, "wameed-" + id + "." + ext);
      } catch (error) { showError(error); }
    };
  }
  $("detail-panel").scrollIntoView({ behavior: "smooth", block: "start" });
}
$("token-button").addEventListener("click", async () => {
  const value = window.prompt("Paste an API token. It is kept only for this browser tab session.");
  if (value) { setToken(value); await refresh(); }
});
$("refresh-button").addEventListener("click", refresh);
$("close-detail").addEventListener("click", () => $("detail-panel").classList.add("hidden"));
$("image-file").addEventListener("change", (event) => {
  $("file-name").textContent = event.target.files[0]?.name || "No file selected";
});
$("upload-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = $("image-file").files[0];
  if (!file) return;
  const form = new FormData();
  form.append("image", file);
  form.append("config_id", $("config-id").value);
  $("upload-message").textContent = "Uploading and queueing inspection…";
  try {
    const response = await request("/api/v1/inspections", { method: "POST", body: form });
    const result = await response.json();
    $("upload-message").textContent = "Inspection " + result.inspection_id.slice(0, 12) + " queued.";
    await refresh();
    if (result.inspection_id) {
      $("detail-panel").classList.remove("hidden");
      $("detail-title").textContent = "Processing " + result.inspection_id.slice(0, 12) + "…";
      $("detail-subtitle").textContent = "Live status events are being received.";
      const protocol = location.protocol === "https:" ? "wss:" : "ws:";
      const socket = new WebSocket(protocol + "//" + location.host +
        "/ws/inspections/" + encodeURIComponent(result.inspection_id));
      socket.onopen = () => socket.send(JSON.stringify({ token: token() }));
      socket.onmessage = async () => {
        try {
          await loadInspections();
          const detail = await request("/api/v1/inspections/" + encodeURIComponent(result.inspection_id));
          const data = await detail.json();
          $("result-status").textContent = data.status;
          if (["COMPLETE", "PARTIAL", "FAILED"].includes(data.status)) {
            socket.close();
            await showInspection(result.inspection_id);
            await loadInspections();
          }
        } catch (error) { showError(error); socket.close(); }
      };
      socket.onerror = () => socket.close();
    }
    $("upload-form").reset();
    $("file-name").textContent = "No file selected";
  } catch (error) {
    showError(error);
  }
});
async function refresh() {
  await checkApi();
  try { await loadInspections(); }
  catch (error) {
    $("inspection-rows").innerHTML = '<tr><td colspan="4" class="empty">' +
      escapeHtml(error.message) + "</td></tr>";
  }
}
window.addEventListener("beforeunload", () => {
  for (const url of objectUrls) URL.revokeObjectURL(url);
});
refresh();
setInterval(() => { loadInspections().catch(() => {}); }, 10000);
