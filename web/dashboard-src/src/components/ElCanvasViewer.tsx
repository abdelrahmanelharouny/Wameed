import { useEffect, useMemo, useRef, useState, type MouseEvent } from "react";
import { Layers, Maximize2, RotateCcw, ZoomIn, ZoomOut } from "lucide-react";
import { fetchBlob } from "../api/client";
import type { ArtifactRecord, CellRecord, ProcessingReport } from "../types/wameed";

interface ElCanvasViewerProps {
  inspectionId: string;
  report: ProcessingReport | null;
  artifacts: ArtifactRecord[];
}

function parseCellBox(cell: CellRecord): { x: number; y: number; w: number; h: number; label: string } | null {
  const label =
    cell.cell_id ??
    (cell.row != null && cell.col != null ? `R${cell.row}C${cell.col}` : cell.index != null ? `C${cell.index}` : "Cell");
  if (Array.isArray(cell.bbox) && cell.bbox.length === 4) {
    const [a, b, c, d] = cell.bbox.map(Number);
    if ([a, b, c, d].every(Number.isFinite)) {
      const looksXyxy = c > a && d > b && c > 0 && d > 0 && (cell.w == null || cell.h == null);
      if (looksXyxy) {
        return { x: a, y: b, w: c - a, h: d - b, label: String(label) };
      }
      return { x: a, y: b, w: c, h: d, label: String(label) };
    }
  }
  if (cell.x != null && cell.y != null && (cell.w != null || cell.width != null) && (cell.h != null || cell.height != null)) {
    return {
      x: Number(cell.x),
      y: Number(cell.y),
      w: Number(cell.w ?? cell.width),
      h: Number(cell.h ?? cell.height),
      label: String(label),
    };
  }
  return null;
}

export function ElCanvasViewer({ inspectionId, report, artifacts }: ElCanvasViewerProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const stageRef = useRef<HTMLDivElement | null>(null);

  const [sourceImg, setSourceImg] = useState<HTMLImageElement | null>(null);
  const [overlayImg, setOverlayImg] = useState<HTMLImageElement | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  // Interactive viewport state
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const dragStartRef = useRef({ x: 0, y: 0, panX: 0, panY: 0 });
  const [cursorPx, setCursorPx] = useState<{ x: number; y: number } | null>(null);

  // Display-only enhancement controls
  const [brightness, setBrightness] = useState(100);
  const [contrast, setContrast] = useState(100);

  // Layer visibility toggles
  const [showGrid, setShowGrid] = useState(true);
  const [showStructures, setShowStructures] = useState(true);
  const [showBoxes, setShowBoxes] = useState(true);
  const [showOverlay, setShowOverlay] = useState(true);
  const [overlayOpacity, setOverlayOpacity] = useState(65);
  const [selectedCellIdx, setSelectedCellIdx] = useState<number | null>(null);

  const imageOverlayArtifact = useMemo(
    () =>
      artifacts.find(
        (a) =>
          (a.kind === "overlay" || a.kind === "mask") &&
          a.content_type.toLowerCase().startsWith("image/"),
      ) ?? null,
    [artifacts],
  );

  const cellBoxes = useMemo(() => {
    const cells = report?.cells ?? [];
    return cells
      .map((cell, idx) => {
        const parsed = parseCellBox(cell);
        return parsed ? { ...parsed, idx } : null;
      })
      .filter((item): item is { x: number; y: number; w: number; h: number; label: string; idx: number } => item !== null);
  }, [report]);

  const detectionBoxes = report?.detection?.boxes ?? [];
  const structuresData = report?.structures ?? {};
  const hasMetallizationHints = Object.keys(structuresData).length > 0;

  // Load authenticated source image blob
  useEffect(() => {
    let cancelled = false;
    let objectUrl: string | null = null;
    setLoading(true);
    setLoadError(null);
    setSourceImg(null);
    setSelectedCellIdx(null);
    setZoom(1);
    setPan({ x: 0, y: 0 });

    (async () => {
      try {
        const blob = await fetchBlob(`/api/v1/inspections/${encodeURIComponent(inspectionId)}/image`);
        if (cancelled) return;
        objectUrl = URL.createObjectURL(blob);
        const img = new Image();
        img.onload = () => {
          if (!cancelled) {
            setSourceImg(img);
            setLoading(false);
          }
        };
        img.onerror = () => {
          if (!cancelled) {
            setLoadError("Could not decode source EL image.");
            setLoading(false);
          }
        };
        img.src = objectUrl;
      } catch (err) {
        if (!cancelled) {
          setLoadError(err instanceof Error ? err.message : "Failed to load source image");
          setLoading(false);
        }
      }
    })();

    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [inspectionId]);

  // Load optional overlay/mask image artifact
  useEffect(() => {
    let cancelled = false;
    let objectUrl: string | null = null;
    setOverlayImg(null);
    if (!imageOverlayArtifact) return undefined;

    (async () => {
      try {
        const blob = await fetchBlob(
          `/api/v1/inspections/${encodeURIComponent(inspectionId)}/artifacts/${encodeURIComponent(
            imageOverlayArtifact.artifact_id,
          )}`,
        );
        if (cancelled) return;
        objectUrl = URL.createObjectURL(blob);
        const img = new Image();
        img.onload = () => {
          if (!cancelled) setOverlayImg(img);
        };
        img.src = objectUrl;
      } catch {
        // non-fatal; overlay simply won't display
      }
    })();

    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [inspectionId, imageOverlayArtifact]);

  // Draw canvas whenever image, transform, filters, or layers change
  useEffect(() => {
    const canvas = canvasRef.current;
    const stage = stageRef.current;
    if (!canvas || !stage) return;

    const rect = stage.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const width = Math.max(1, Math.floor(rect.width));
    const height = Math.max(1, Math.floor(rect.height));
    if (canvas.width !== width * dpr || canvas.height !== height * dpr) {
      canvas.width = width * dpr;
      canvas.height = height * dpr;
    }

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);
    ctx.fillStyle = "#050a10";
    ctx.fillRect(0, 0, width, height);

    if (!sourceImg) return;

    const fitScale = Math.min((width - 24) / sourceImg.naturalWidth, (height - 24) / sourceImg.naturalHeight);
    const scale = fitScale * zoom;
    const drawW = sourceImg.naturalWidth * scale;
    const drawH = sourceImg.naturalHeight * scale;
    const originX = (width - drawW) / 2 + pan.x;
    const originY = (height - drawH) / 2 + pan.y;

    // 1. Source EL Image with display-only brightness/contrast (raw pixels, no default smoothing)
    ctx.save();
    ctx.filter = `brightness(${brightness}%) contrast(${contrast}%)`;
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(sourceImg, originX, originY, drawW, drawH);
    ctx.restore();

    // 2. Attached Mask / Overlay artifact (P7/P13)
    if (showOverlay && overlayImg) {
      ctx.save();
      ctx.globalAlpha = overlayOpacity / 100;
      ctx.drawImage(overlayImg, originX, originY, drawW, drawH);
      ctx.restore();
    }

    // 3. Phase 4 Cell Grid boxes
    if (showGrid && cellBoxes.length > 0) {
      ctx.save();
      ctx.lineWidth = 1.5;
      ctx.font = "600 10px ui-monospace, monospace";
      for (const box of cellBoxes) {
        const isSel = selectedCellIdx === box.idx;
        const bx = originX + box.x * scale;
        const by = originY + box.y * scale;
        const bw = box.w * scale;
        const bh = box.h * scale;
        ctx.strokeStyle = isSel ? "#f1cd8b" : "#85d5c6";
        ctx.fillStyle = isSel ? "rgba(241, 205, 139, 0.16)" : "rgba(133, 213, 198, 0.05)";
        ctx.fillRect(bx, by, bw, bh);
        ctx.strokeRect(bx, by, bw, bh);
        ctx.fillStyle = isSel ? "#f1cd8b" : "#85d5c6";
        ctx.fillText(box.label, bx + 4, by + 12);
      }
      ctx.restore();
    }

    // 4. Optional Phase 4/9 metallization lines if coordinates exist
    if (showStructures && Array.isArray(structuresData.busbar_y_px)) {
      ctx.save();
      ctx.strokeStyle = "rgba(136, 223, 196, 0.65)";
      ctx.setLineDash([5, 4]);
      ctx.lineWidth = 1;
      for (const yRaw of structuresData.busbar_y_px as unknown[]) {
        const y = Number(yRaw);
        if (Number.isFinite(y)) {
          const sy = originY + y * scale;
          ctx.beginPath();
          ctx.moveTo(originX, sy);
          ctx.lineTo(originX + drawW, sy);
          ctx.stroke();
        }
      }
      ctx.restore();
    }

    // 5. Phase 6 Detection Boxes
    if (showBoxes && detectionBoxes.length > 0) {
      ctx.save();
      ctx.lineWidth = 2;
      ctx.font = "700 10px ui-monospace, monospace";
      for (const b of detectionBoxes) {
        const bx = originX + b.x1 * scale;
        const by = originY + b.y1 * scale;
        const bw = (b.x2 - b.x1) * scale;
        const bh = (b.y2 - b.y1) * scale;
        ctx.strokeStyle = "#ff9e96";
        ctx.fillStyle = "rgba(255, 158, 150, 0.1)";
        ctx.fillRect(bx, by, bw, bh);
        ctx.strokeRect(bx, by, bw, bh);
        const tag = `${b.class_name} ${(b.score * 100).toFixed(0)}%`;
        const tagW = ctx.measureText(tag).width + 8;
        ctx.fillStyle = "#3d2122";
        ctx.fillRect(bx, Math.max(0, by - 16), tagW, 15);
        ctx.fillStyle = "#ffcdc9";
        ctx.fillText(tag, bx + 4, Math.max(11, by - 5));
      }
      ctx.restore();
    }
  }, [
    sourceImg,
    overlayImg,
    zoom,
    pan,
    brightness,
    contrast,
    showGrid,
    showStructures,
    showBoxes,
    showOverlay,
    overlayOpacity,
    cellBoxes,
    detectionBoxes,
    structuresData,
    selectedCellIdx,
  ]);

  function getImageCoords(event: MouseEvent<HTMLDivElement>): { x: number; y: number } | null {
    if (!sourceImg || !stageRef.current) return null;
    const rect = stageRef.current.getBoundingClientRect();
    const fitScale = Math.min(
      (rect.width - 24) / sourceImg.naturalWidth,
      (rect.height - 24) / sourceImg.naturalHeight,
    );
    const scale = fitScale * zoom;
    const drawW = sourceImg.naturalWidth * scale;
    const drawH = sourceImg.naturalHeight * scale;
    const originX = (rect.width - drawW) / 2 + pan.x;
    const originY = (rect.height - drawH) / 2 + pan.y;
    const mx = event.clientX - rect.left;
    const my = event.clientY - rect.top;
    const ix = (mx - originX) / scale;
    const iy = (my - originY) / scale;
    if (ix < 0 || iy < 0 || ix > sourceImg.naturalWidth || iy > sourceImg.naturalHeight) return null;
    return { x: Math.round(ix), y: Math.round(iy) };
  }

  function handleMouseDown(event: MouseEvent<HTMLDivElement>) {
    setDragging(true);
    dragStartRef.current = { x: event.clientX, y: event.clientY, panX: pan.x, panY: pan.y };
  }

  function handleMouseMove(event: MouseEvent<HTMLDivElement>) {
    setCursorPx(getImageCoords(event));
    if (!dragging) return;
    setPan({
      x: dragStartRef.current.panX + (event.clientX - dragStartRef.current.x),
      y: dragStartRef.current.panY + (event.clientY - dragStartRef.current.y),
    });
  }

  function handleMouseUp(event: MouseEvent<HTMLDivElement>) {
    const moved =
      Math.abs(event.clientX - dragStartRef.current.x) + Math.abs(event.clientY - dragStartRef.current.y);
    setDragging(false);
    if (moved < 5 && cellBoxes.length > 0) {
      const coords = getImageCoords(event);
      if (coords) {
        const hit = cellBoxes.find(
          (b) => coords.x >= b.x && coords.x <= b.x + b.w && coords.y >= b.y && coords.y <= b.y + b.h,
        );
        setSelectedCellIdx(hit ? hit.idx : null);
      }
    }
  }

  // Non-passive wheel listener so zoom prevents page scroll without console warning
  useEffect(() => {
    const stage = stageRef.current;
    if (!stage) return undefined;
    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      const factor = event.deltaY < 0 ? 1.15 : 0.87;
      setZoom((prev) => Math.max(0.5, Math.min(5, Number((prev * factor).toFixed(2)))));
    };
    stage.addEventListener("wheel", onWheel, { passive: false });
    return () => stage.removeEventListener("wheel", onWheel);
  }, []);

  function resetView() {
    setZoom(1);
    setPan({ x: 0, y: 0 });
    setBrightness(100);
    setContrast(100);
  }

  const selectedCell = selectedCellIdx != null ? report?.cells?.[selectedCellIdx] : null;

  return (
    <div className="canvas-card">
      <div className="canvas-toolbar">
        <div className="canvas-toolbar-title">
          <span>EL CAPTURE VIEW</span>
          <span className="mono">{sourceImg ? `${sourceImg.naturalWidth}×${sourceImg.naturalHeight} px` : "—"}</span>
        </div>
        <div className="canvas-tools-group">
          <button type="button" className="btn btn-sm btn-quiet" onClick={() => setZoom((z) => Math.max(0.5, +(z - 0.25).toFixed(2)))} aria-label="Zoom out">
            <ZoomOut size={14} />
          </button>
          <span className="mono" style={{ fontSize: 11, minWidth: 42, textAlign: "center" }}>
            {Math.round(zoom * 100)}%
          </span>
          <button type="button" className="btn btn-sm btn-quiet" onClick={() => setZoom((z) => Math.min(5, +(z + 0.25).toFixed(2)))} aria-label="Zoom in">
            <ZoomIn size={14} />
          </button>
          <button type="button" className="btn btn-sm btn-quiet" onClick={() => { setZoom(1); setPan({ x: 0, y: 0 }); }} aria-label="Fit to view">
            <Maximize2 size={14} /> Fit
          </button>
        </div>
        <button type="button" className="btn btn-sm btn-quiet" onClick={resetView}>
          <RotateCcw size={13} /> Reset
        </button>
      </div>

      <div
        ref={stageRef}
        className={`canvas-stage ${dragging ? "dragging" : ""}`}
        onMouseDown={handleMouseDown}
        onMouseMove={handleMouseMove}
        onMouseUp={handleMouseUp}
        onMouseLeave={() => { setDragging(false); setCursorPx(null); }}
      >
        <canvas ref={canvasRef} />
        {(loading || loadError) && (
          <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", padding: 16, fontSize: 12, color: loadError ? "var(--bad)" : "var(--text-secondary)" }}>
            {loadError || "Loading authenticated EL image…"}
          </div>
        )}
        <div className="canvas-hud">
          <span>
            {sourceImg ? `${sourceImg.naturalWidth}×${sourceImg.naturalHeight} px` : "—"}
          </span>
          <span>
            {cursorPx ? `x:${cursorPx.x} y:${cursorPx.y}` : "Drag to pan · Scroll to zoom"}
          </span>
        </div>
      </div>

      <div className="canvas-controls">
        <div className="canvas-controls-head">
          <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
            <Layers size={13} /> Layers &amp; Display-Only Adjustments
          </span>
          <span>Original pixels untouched</span>
        </div>

        <div className="layer-toggles">
          <button
            type="button"
            className={`layer-chip ${showGrid && cellBoxes.length > 0 ? "active" : ""}`}
            aria-pressed={showGrid && cellBoxes.length > 0}
            onClick={() => setShowGrid((v) => !v)}
          >
            Grid (P4) {cellBoxes.length > 0 ? `· ${cellBoxes.length}` : ""}
          </button>
          <button
            type="button"
            className={`layer-chip ${showStructures && hasMetallizationHints ? "active" : ""}`}
            aria-pressed={showStructures && hasMetallizationHints}
            onClick={() => setShowStructures((v) => !v)}
            disabled={!hasMetallizationHints}
          >
            Metallization (P4/P9)
          </button>
          <button
            type="button"
            className={`layer-chip ${showBoxes && detectionBoxes.length > 0 ? "active" : ""}`}
            aria-pressed={showBoxes && detectionBoxes.length > 0}
            onClick={() => setShowBoxes((v) => !v)}
            disabled={detectionBoxes.length === 0}
          >
            Boxes (P6) {detectionBoxes.length > 0 ? `· ${detectionBoxes.length}` : ""}
          </button>
          <button
            type="button"
            className={`layer-chip ${showOverlay && Boolean(imageOverlayArtifact) ? "active" : ""}`}
            aria-pressed={showOverlay && Boolean(imageOverlayArtifact)}
            onClick={() => setShowOverlay((v) => !v)}
            disabled={!imageOverlayArtifact}
          >
            Mask/Overlay (P7/P13)
          </button>
        </div>

        <div className="slider-row">
          <label htmlFor={`br-${inspectionId}`}>Brightness</label>
          <input id={`br-${inspectionId}`} type="range" min={50} max={200} value={brightness} onChange={(e) => setBrightness(Number(e.target.value))} />
          <span className="mono">{brightness}%</span>
        </div>
        <div className="slider-row">
          <label htmlFor={`ct-${inspectionId}`}>Contrast</label>
          <input id={`ct-${inspectionId}`} type="range" min={50} max={250} value={contrast} onChange={(e) => setContrast(Number(e.target.value))} />
          <span className="mono">{contrast}%</span>
        </div>
        {imageOverlayArtifact && showOverlay && (
          <div className="slider-row">
            <label htmlFor={`op-${inspectionId}`}>Overlay</label>
            <input id={`op-${inspectionId}`} type="range" min={0} max={100} value={overlayOpacity} onChange={(e) => setOverlayOpacity(Number(e.target.value))} />
            <span className="mono">{overlayOpacity}%</span>
          </div>
        )}

        {selectedCell && (
          <div className="sub-card" style={{ padding: 10 }}>
            <h4 style={{ marginBottom: 4 }}>Selected cell #{selectedCellIdx! + 1}</h4>
            <pre className="json-box" style={{ maxHeight: 110 }}>{JSON.stringify(selectedCell, null, 2)}</pre>
          </div>
        )}
      </div>
    </div>
  );
}
