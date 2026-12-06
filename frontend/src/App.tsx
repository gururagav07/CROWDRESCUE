import React, { useEffect, useRef, useState } from "react";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { Layout, NavTab } from "./components/Layout";
import { LoginPage } from "./pages/LoginPage";
import { DashboardPage } from "./pages/DashboardPage";
import { CamerasPage } from "./pages/CamerasPage";
import { HeatmapAndRiskPage } from "./pages/HeatmapAndRiskPage";
import { EmergenciesPage } from "./pages/EmergenciesPage";
import { ZonesPage } from "./pages/ZonesPage";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { apiFetch, getWebSocketUrl } from "./services/api";
import { CameraTelemetry, DashboardSummary } from "./types";

const AuthenticatedApp: React.FC = () => {
  const { user, loading } = useAuth();
  const [activeTab, setActiveTab] = useState<NavTab>("dashboard");
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [telemetryByCam, setTelemetryByCam] = useState<Record<number, CameraTelemetry>>({});
  const [wsConnected, setWsConnected] = useState(false);
  const [toastAlert, setToastAlert] = useState<any>(null);
  const [browserPushGranted, setBrowserPushGranted] = useState(
    typeof Notification !== "undefined" && Notification.permission === "granted"
  );
  const wsRef = useRef<WebSocket | null>(null);

  const fetchSummary = async () => {
    try {
      const data = await apiFetch<DashboardSummary>("/api/dashboard/summary");
      setSummary(data);
    } catch {
      // handled cleanly
    }
  };

  useEffect(() => {
    if (!user) return;
    fetchSummary();
    const pollId = setInterval(fetchSummary, 3500);

    let reconnectTimer: number | undefined;
    const connectWs = () => {
      const ws = new WebSocket(getWebSocketUrl());
      wsRef.current = ws;

      ws.onopen = () => {
        setWsConnected(true);
      };

      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.type === "camera_telemetry" && msg.data) {
            const tel = msg.data as CameraTelemetry;
            setTelemetryByCam((prev) => ({ ...prev, [tel.camera_id]: tel }));
          } else if (msg.type === "emergency_alert" && msg.alert) {
            setToastAlert(msg.alert);
            fetchSummary();
            if (typeof Notification !== "undefined" && Notification.permission === "granted") {
              new Notification(`CrowdRescue ${msg.alert.severity} Alert`, {
                body: `${msg.alert.location_name}: ${msg.alert.title}`,
              });
            }
          }
        } catch {
          // ignore malformed messages
        }
      };

      ws.onclose = () => {
        setWsConnected(false);
        reconnectTimer = window.setTimeout(connectWs, 3000);
      };
    };

    connectWs();
    return () => {
      clearInterval(pollId);
      if (reconnectTimer) clearTimeout(reconnectTimer);
      wsRef.current?.close();
    };
  }, [user]);

  const requestBrowserPush = async () => {
    if (typeof Notification === "undefined") return;
    const perm = await Notification.requestPermission();
    setBrowserPushGranted(perm === "granted");
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-[#050914] flex items-center justify-center text-cyan-400 text-sm">
        Initializing CrowdRescue Security Operations Center...
      </div>
    );
  }

  if (!user) {
    return <LoginPage />;
  }

  return (
    <Layout
      activeTab={activeTab}
      onSelectTab={setActiveTab}
      wsConnected={wsConnected}
      activeEmergencies={summary?.kpis.active_emergencies ?? 0}
      browserPushGranted={browserPushGranted}
      onRequestBrowserPush={requestBrowserPush}
    >
      {toastAlert && (
        <div className="mb-4 p-4 rounded-xl bg-red-950/70 border border-red-500/60 flex items-center justify-between gap-4 shadow-lg">
          <div>
            <div className="text-xs font-bold text-red-400">
              CROWDRESCUE – {toastAlert.severity} ALERT ({toastAlert.alert_code})
            </div>
            <div className="text-sm font-semibold text-white">{toastAlert.title}</div>
            <div className="text-xs text-slate-300">
              {toastAlert.location_name} • {toastAlert.camera_code} • People: {toastAlert.people_detected}
            </div>
          </div>
          <div className="flex gap-2">
            <button
              onClick={() => {
                setActiveTab("emergencies");
                setToastAlert(null);
              }}
              className="px-3 py-1.5 rounded-lg bg-red-500 text-white text-xs font-semibold"
            >
              Review Incident
            </button>
            <button
              onClick={() => setToastAlert(null)}
              className="px-3 py-1.5 rounded-lg bg-slate-800 text-slate-300 text-xs"
            >
              Dismiss
            </button>
          </div>
        </div>
      )}

      {activeTab === "dashboard" && <DashboardPage summary={summary} onNavigate={setActiveTab} />}
      {activeTab === "cameras" && <CamerasPage telemetryByCam={telemetryByCam} />}
      {activeTab === "heatmap" && <HeatmapAndRiskPage telemetryByCam={telemetryByCam} />}
      {activeTab === "emergencies" && <EmergenciesPage />}
      {activeTab === "zones" && <ZonesPage />}
      {activeTab === "analytics" && <AnalyticsPage />}
      {activeTab === "settings" && <SettingsPage />}
    </Layout>
  );
};

export function App() {
  return (
    <AuthProvider>
      <AuthenticatedApp />
    </AuthProvider>
  );
}

export default App;
