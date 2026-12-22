import { useCallback, useEffect, useState } from "react";
import { GitCompare, KeyRound, LayoutDashboard, ShieldCheck, SlidersHorizontal } from "lucide-react";
import logoWameed from "./assets/logo-wameed.png";
import {
  fetchConfigs,
  fetchHealth,
  fetchInspections,
  fetchMe,
  getStoredToken,
  setStoredToken,
} from "./api/client";
import { AuditAccessView } from "./components/AuditAccessView";
import { AuthModal } from "./components/AuthModal";
import { CompareView } from "./components/CompareView";
import { InspectionsView } from "./components/InspectionsView";
import { SystemGatesView } from "./components/SystemGatesView";
import type { InspectionSummary, UserIdentity, WorkspaceKey } from "./types/wameed";

export function App() {
  const [workspace, setWorkspace] = useState<WorkspaceKey>("inspections");
  const [apiState, setApiState] = useState<"checking" | "online" | "offline">("checking");
  const [identity, setIdentity] = useState<UserIdentity | null>(null);
  const [authModalOpen, setAuthModalOpen] = useState(false);

  const [configs, setConfigs] = useState<string[]>([]);
  const [inspections, setInspections] = useState<InspectionSummary[]>([]);
  const [loadingList, setLoadingList] = useState(false);
  const [listError, setListError] = useState<string | null>(null);

  const refreshHealth = useCallback(async () => {
    try {
      await fetchHealth();
      setApiState("online");
    } catch {
      setApiState("offline");
    }
  }, []);

  const refreshSessionAndData = useCallback(async () => {
    await refreshHealth();
    if (!getStoredToken()) {
      setIdentity(null);
      setInspections([]);
      setListError(null);
      return;
    }
    setLoadingList(true);
    setListError(null);
    try {
      const me = await fetchMe();
      setIdentity(me);
      const [cfgList, inspList] = await Promise.all([
        fetchConfigs().catch(() => []),
        fetchInspections(100),
      ]);
      setConfigs(cfgList);
      setInspections(inspList);
    } catch (err) {
      setIdentity(null);
      setInspections([]);
      setListError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoadingList(false);
    }
  }, [refreshHealth]);

  useEffect(() => {
    refreshSessionAndData();
    const timer = window.setInterval(() => {
      if (getStoredToken()) {
        fetchInspections(100).then(setInspections).catch(() => {});
      }
    }, 10000);
    return () => window.clearInterval(timer);
  }, [refreshSessionAndData]);

  async function handleConnect(token: string) {
    setStoredToken(token);
    try {
      const me = await fetchMe();
      setIdentity(me);
      const [cfgList, inspList] = await Promise.all([
        fetchConfigs().catch(() => []),
        fetchInspections(100),
      ]);
      setConfigs(cfgList);
      setInspections(inspList);
      setListError(null);
    } catch (err) {
      setStoredToken("");
      setIdentity(null);
      throw err;
    }
  }

  function handleDisconnect() {
    setStoredToken("");
    setIdentity(null);
    setInspections([]);
    setConfigs([]);
    setListError(null);
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <a
          className="brand"
          href="/dashboard"
          onClick={(e) => {
            e.preventDefault();
            setWorkspace("inspections");
          }}
        >
          <img className="brand-logo" src={logoWameed} alt="Wameed" />
          <span className="brand-text">
            <span className="sr-only">Wameed</span>
            <small>INSPECTION CONSOLE</small>
          </span>
        </a>

        <nav className="nav-tabs" aria-label="Primary workspaces">
          <button
            type="button"
            className={`nav-tab ${workspace === "inspections" ? "active" : ""}`}
            onClick={() => setWorkspace("inspections")}
          >
            <LayoutDashboard size={14} /> Inspections
          </button>
          <button
            type="button"
            className={`nav-tab ${workspace === "compare" ? "active" : ""}`}
            onClick={() => setWorkspace("compare")}
          >
            <GitCompare size={14} /> Compare
          </button>
          <button
            type="button"
            className={`nav-tab ${workspace === "system" ? "active" : ""}`}
            onClick={() => setWorkspace("system")}
          >
            <SlidersHorizontal size={14} /> System &amp; Gates
          </button>
          <button
            type="button"
            className={`nav-tab ${workspace === "audit" ? "active" : ""}`}
            onClick={() => setWorkspace("audit")}
          >
            <ShieldCheck size={14} /> Audit &amp; Access
          </button>
        </nav>

        <div className="top-actions">
          <span className={`status-dot ${apiState}`}>
            <span className="status-text-hide">
              {apiState === "online" ? "API online" : apiState === "offline" ? "API offline" : "Checking…"}
            </span>
          </span>
          {identity && (
            <span className={`role-pill ${identity.role}`}>{identity.role}</span>
          )}
          <button type="button" className="btn btn-quiet btn-sm" onClick={() => setAuthModalOpen(true)}>
            <KeyRound size={13} /> {identity ? "Token" : "API token"}
          </button>
        </div>
      </header>

      <main className="main-shell">
        {workspace === "inspections" && (
          <InspectionsView
            identity={identity}
            configs={configs}
            inspections={inspections}
            loadingList={loadingList}
            listError={listError}
            onRefresh={refreshSessionAndData}
            onOpenAuth={() => setAuthModalOpen(true)}
          />
        )}
        {workspace === "compare" && (
          <CompareView
            identity={identity}
            inspections={inspections}
            onOpenAuth={() => setAuthModalOpen(true)}
          />
        )}
        {workspace === "system" && (
          <SystemGatesView
            identity={identity}
            onOpenAuth={() => setAuthModalOpen(true)}
          />
        )}
        {workspace === "audit" && (
          <AuditAccessView
            identity={identity}
            onOpenAuth={() => setAuthModalOpen(true)}
          />
        )}
      </main>

      <footer className="footer">
        <span>Wameed · Evidence-led EL diagnostics (React + TypeScript · offline-ready)</span>
        <span>Source images and reports remain linked by inspection ID and SHA-256.</span>
      </footer>

      <AuthModal
        open={authModalOpen}
        identity={identity}
        hasToken={Boolean(getStoredToken())}
        onClose={() => setAuthModalOpen(false)}
        onConnect={handleConnect}
        onDisconnect={handleDisconnect}
      />
    </div>
  );
}
export default App;
