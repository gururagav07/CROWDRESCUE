import React, { useEffect, useState } from "react";
import { Activity, AlertTriangle, CheckCircle2, Eye, Flame, ShieldAlert, UserCheck } from "lucide-react";
import { apiFetch, getCameraStreamUrl } from "../services/api";
import { Camera, CameraTelemetry, EmergencyAlert } from "../types";

interface HeatmapAndRiskPageProps {
  telemetryByCam: Record<number, CameraTelemetry>;
}

export const HeatmapAndRiskPage: React.FC<HeatmapAndRiskPageProps> = ({ telemetryByCam }) => {
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [selectedCamId, setSelectedCamId] = useState<number | null>(null);
  const [riskEvents, setRiskEvents] = useState<any[]>([]);
  const [fallAlerts, setFallAlerts] = useState<EmergencyAlert[]>([]);

  const loadData = async () => {
    const [cams, risks, alerts] = await Promise.all([
      apiFetch<Camera[]>("/api/cameras"),
      apiFetch<any[]>("/api/risk-events?limit=30"),
      apiFetch<EmergencyAlert[]>("/api/alerts?alert_type=POSSIBLE_FALL&limit=20"),
    ]);
    setCameras(cams);
    setRiskEvents(risks);
    setFallAlerts(alerts);
    if (selectedCamId === null && cams.length > 0) {
      setSelectedCamId(cams[0].id);
    }
  };

  useEffect(() => {
    loadData();
    const id = setInterval(loadData, 5000);
    return () => clearInterval(id);
  }, []);

  const handleFallVerify = async (alertId: number, status: string) => {
    await apiFetch(`/api/alerts/${alertId}/action`, {
      method: "POST",
      body: JSON.stringify({ status, notes: `Fall verification marked ${status} by operator` }),
    });
    await loadData();
  };

  const activeTel = selectedCamId ? telemetryByCam[selectedCamId] : undefined;
  const grid = activeTel?.heatmap_grid;

  const cellColor = (v: number) => {
    if (v < 0.12) return "rgba(34, 197, 94, 0.25)";
    if (v < 0.35) return "rgba(34, 197, 94, 0.72)";
    if (v < 0.58) return "rgba(234, 179, 8, 0.85)";
    if (v < 0.80) return "rgba(249, 115, 22, 0.90)";
    return "rgba(239, 68, 68, 0.95)";
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white">AI Crowd Heatmap, Risk Engine &amp; Fall Detection</h1>
          <p className="text-xs text-slate-400">
            Multi-indicator crowd risk assessment (density, optical flow speed, surge, compression) &amp; pose-assisted fall checks.
          </p>
        </div>
        <select
          className="soc-input w-64"
          value={selectedCamId ?? ""}
          onChange={(e) => setSelectedCamId(Number(e.target.value))}
        >
          {cameras.map((c) => (
            <option key={c.id} value={c.id}>
              {c.camera_code} – {c.name} ({c.status})
            </option>
          ))}
        </select>
      </div>

      {/* Heatmap Legend + Live Overlay + Spatial Matrix */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <div className="soc-panel p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white flex items-center gap-2">
              <Flame className="w-4 h-4 text-orange-400" />
              Live Camera Crowd Density Heatmap
            </h2>
            <div className="flex items-center gap-2 text-[10px] font-semibold">
              <span className="px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-400">GREEN Low</span>
              <span className="px-2 py-0.5 rounded bg-yellow-500/20 text-yellow-300">YELLOW Mod</span>
              <span className="px-2 py-0.5 rounded bg-orange-500/20 text-orange-400">ORANGE High</span>
              <span className="px-2 py-0.5 rounded bg-red-500/20 text-red-400">RED Critical</span>
            </div>
          </div>
          <div className="aspect-video bg-black rounded-lg overflow-hidden flex items-center justify-center border border-slate-800">
            {selectedCamId && cameras.find((c) => c.id === selectedCamId)?.status === "ONLINE" ? (
              <img
                src={getCameraStreamUrl(selectedCamId, true)}
                alt="Live Crowd Heatmap"
                className="w-full h-full object-contain"
              />
            ) : (
              <div className="text-xs text-slate-500">Start the selected camera to view live AI heatmap footage.</div>
            )}
          </div>
        </div>

        <div className="soc-panel p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white">Spatial Concentration Grid (32×18)</h2>
            <span className="text-xs text-cyan-400 font-mono">
              Density: {(activeTel?.crowd_density_psm ?? 0).toFixed(2)} p/m²
            </span>
          </div>
          {grid ? (
            <div
              className="grid gap-0.5 bg-slate-950 p-2 rounded-lg border border-slate-800 aspect-video"
              style={{ gridTemplateColumns: `repeat(${grid[0]?.length || 32}, minmax(0, 1fr))` }}
            >
              {grid.flatMap((row, rIdx) =>
                row.map((val, cIdx) => (
                  <div
                    key={`${rIdx}-${cIdx}`}
                    title={`Intensity ${(val * 100).toFixed(0)}%`}
                    style={{ backgroundColor: cellColor(val) }}
                    className="rounded-[2px] transition-colors duration-300"
                  />
                ))
              )}
            </div>
          ) : (
            <div className="aspect-video bg-slate-950 rounded-lg border border-slate-800 flex items-center justify-center text-xs text-slate-500">
              Waiting for active camera heatmap telemetry...
            </div>
          )}

          {/* Zone-wise Density Bars */}
          <div className="space-y-2 pt-2">
            {(activeTel?.zones || []).map((z) => (
              <div key={z.zone_id} className="text-xs">
                <div className="flex justify-between mb-1">
                  <span className="text-slate-200">{z.name}</span>
                  <span className="text-slate-400">
                    {z.occupancy}/{z.max_capacity} ({z.density_psm} p/m²) •{" "}
                    <strong className="text-cyan-400">{z.risk_level}</strong>
                  </span>
                </div>
                <div className="h-2 bg-slate-800 rounded-full overflow-hidden">
                  <div
                    className={`h-full transition-all ${
                      z.risk_level === "CRITICAL"
                        ? "bg-red-500"
                        : z.risk_level === "HIGH"
                        ? "bg-orange-500"
                        : z.risk_level === "MODERATE"
                        ? "bg-yellow-400"
                        : "bg-emerald-500"
                    }`}
                    style={{ width: `${Math.min(100, z.occupancy_pct)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Multi-Indicator Risk Analysis Panel */}
      <div className="soc-panel p-5 space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <Activity className="w-4 h-4 text-cyan-400" />
              Intelligent Crowd Risk Analysis Engine
            </h2>
            <p className="text-xs text-slate-400">
              Uses calibrated multi-indicator thresholds. Human operator verification is always required before declaring an emergency.
            </p>
          </div>
          <span className="px-3 py-1 rounded-full bg-blue-500/15 border border-blue-500/40 text-blue-300 text-xs font-medium flex items-center gap-1.5">
            <UserCheck className="w-3.5 h-3.5" />
            Human-in-the-Loop Verification Active
          </span>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 text-xs">
          <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
            <div className="text-slate-400">Risk Score</div>
            <div className="text-xl font-bold text-white">{activeTel?.risk_score ?? 0} / 100</div>
          </div>
          <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
            <div className="text-slate-400">Risk Category</div>
            <div className="text-lg font-bold text-cyan-400">{activeTel?.risk_level ?? "NORMAL"}</div>
          </div>
          <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
            <div className="text-slate-400">Flow Speed</div>
            <div className="text-lg font-bold text-white">{activeTel?.avg_flow_speed ?? 0} px/f</div>
          </div>
          <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
            <div className="text-slate-400">Surge Index</div>
            <div className="text-lg font-bold text-amber-400">{activeTel?.surge_index ?? 0}</div>
          </div>
          <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
            <div className="text-slate-400">Compression</div>
            <div className="text-lg font-bold text-orange-400">{activeTel?.compression_index ?? 0}</div>
          </div>
          <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
            <div className="text-slate-400">Occupancy %</div>
            <div className="text-lg font-bold text-emerald-400">{activeTel?.occupancy_pct ?? 0}%</div>
          </div>
        </div>

        {activeTel && (
          <div className="p-3.5 rounded-lg bg-slate-900/90 border border-slate-800 text-xs space-y-1">
            <div className="text-slate-300">
              <strong>Assessment Reason:</strong> {activeTel.risk_reason}
            </div>
            <div className="text-cyan-300">
              <strong>Recommended Response:</strong> {activeTel.recommended_response}
            </div>
          </div>
        )}
      </div>

      {/* Fall Detection Verification Queue */}
      <div className="soc-panel p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 text-red-400" />
              Fall Detection Monitor (Pose + Temporal Immobility)
            </h2>
            <p className="text-xs text-slate-400">
              Horizontal postures require sustained immobility or pose angle confirmation and operator verification.
            </p>
          </div>
        </div>

        {fallAlerts.length === 0 ? (
          <div className="p-6 text-center text-xs text-slate-500 border border-dashed border-slate-800 rounded-lg">
            No fall detection alerts recorded.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {fallAlerts.map((fa) => (
              <div key={fa.id} className="p-4 rounded-lg bg-slate-900/90 border border-slate-800 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-orange-400">{fa.alert_code} • {fa.camera_code}</span>
                  <span className="px-2 py-0.5 text-[10px] rounded bg-slate-800 text-cyan-300 font-mono">
                    {fa.status}
                  </span>
                </div>
                <div className="text-xs text-white font-semibold">{fa.title}</div>
                <div className="text-[11px] text-slate-400">{fa.description}</div>
                {fa.snapshot_path && (
                  <img src={fa.snapshot_path} alt="Fall snapshot" className="w-full h-40 object-cover rounded border border-slate-800" />
                )}
                <div className="flex flex-wrap gap-2 pt-1">
                  <button
                    onClick={() => handleFallVerify(fa.id, "CONFIRMED")}
                    className="px-2.5 py-1 rounded text-[11px] font-semibold bg-red-500/20 text-red-300 border border-red-500/40 hover:bg-red-500/30"
                  >
                    Confirmed Incident
                  </button>
                  <button
                    onClick={() => handleFallVerify(fa.id, "INVESTIGATING")}
                    className="px-2.5 py-1 rounded text-[11px] font-semibold bg-amber-500/20 text-amber-300 border border-amber-500/40 hover:bg-amber-500/30"
                  >
                    Under Investigation
                  </button>
                  <button
                    onClick={() => handleFallVerify(fa.id, "FALSE_ALARM")}
                    className="px-2.5 py-1 rounded text-[11px] font-semibold bg-slate-700 text-slate-300 hover:bg-slate-600"
                  >
                    False Alarm
                  </button>
                  <button
                    onClick={() => handleFallVerify(fa.id, "RESOLVED")}
                    className="px-2.5 py-1 rounded text-[11px] font-semibold bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 hover:bg-emerald-500/30"
                  >
                    Resolved
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Recent Risk Events Log */}
      <div className="soc-panel p-5">
        <h3 className="text-sm font-semibold text-white mb-3">Recent Crowd Risk Events</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="text-slate-400 border-b border-slate-800">
              <tr>
                <th className="py-2 pr-3">Time</th>
                <th className="py-2 pr-3">Zone</th>
                <th className="py-2 pr-3">Category</th>
                <th className="py-2 pr-3">Score</th>
                <th className="py-2 pr-3">Density</th>
                <th className="py-2 pr-3">Reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {riskEvents.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-6 text-center text-slate-500">
                    No high or critical risk events recorded.
                  </td>
                </tr>
              ) : (
                riskEvents.map((r) => (
                  <tr key={r.id}>
                    <td className="py-2 pr-3 text-slate-400">{new Date(r.detected_at).toLocaleTimeString()}</td>
                    <td className="py-2 pr-3 text-white">{r.zone}</td>
                    <td className="py-2 pr-3 font-bold text-orange-400">{r.risk_category}</td>
                    <td className="py-2 pr-3">{r.risk_score}</td>
                    <td className="py-2 pr-3">{r.density_psm} p/m²</td>
                    <td className="py-2 pr-3 text-slate-300">{r.reason}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
