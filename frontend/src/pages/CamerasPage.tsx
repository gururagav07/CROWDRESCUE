import React, { useEffect, useState } from "react";
import {
  Camera as CameraIcon,
  Flame,
  Play,
  Plus,
  RefreshCw,
  Settings2,
  Square,
  Trash2,
  Usb,
  Users,
  Video,
} from "lucide-react";
import { apiFetch, getCameraStreamUrl } from "../services/api";
import { Camera, CameraTelemetry, Location } from "../types";
import { useAuth } from "../context/AuthContext";

interface CamerasPageProps {
  telemetryByCam: Record<number, CameraTelemetry>;
}

export const CamerasPage: React.FC<CamerasPageProps> = ({ telemetryByCam }) => {
  const { hasRole } = useAuth();
  const canConfigure = hasRole("SUPER_ADMIN", "ADMINISTRATOR");
  const canControl = hasRole("SUPER_ADMIN", "ADMINISTRATOR", "OPERATOR");

  const [cameras, setCameras] = useState<Camera[]>([]);
  const [locations, setLocations] = useState<Location[]>([]);
  const [webcams, setWebcams] = useState<{ index: number; uri: string; label: string }[]>([]);
  const [heatmapMap, setHeatmapMap] = useState<Record<number, boolean>>({});
  const [showAdd, setShowAdd] = useState(false);
  const [editingCam, setEditingCam] = useState<Camera | null>(null);
  const [error, setError] = useState("");
  const [discovering, setDiscovering] = useState(false);

  const [form, setForm] = useState({
    camera_code: "CAM_02",
    name: "New Monitoring Camera",
    location_id: 1,
    source_type: "WEBCAM",
    source_uri: "0",
    confidence_threshold: 0.4,
    entry_direction: "DOWN",
    line_y: 0.55,
  });

  const loadData = async () => {
    try {
      const [cams, locs] = await Promise.all([
        apiFetch<Camera[]>("/api/cameras"),
        apiFetch<Location[]>("/api/locations"),
      ]);
      setCameras(cams);
      setLocations(locs);
      if (locs.length > 0 && !locs.some((l) => l.id === form.location_id)) {
        setForm((f) => ({ ...f, location_id: locs[0].id }));
      }
    } catch (err: any) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadData();
    const id = setInterval(loadData, 5000);
    return () => clearInterval(id);
  }, []);

  const handleDiscoverWebcams = async () => {
    setDiscovering(true);
    try {
      const res = await apiFetch<{ webcams: { index: number; uri: string; label: string }[] }>(
        "/api/cameras/discover/webcams"
      );
      setWebcams(res.webcams);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setDiscovering(false);
    }
  };

  const handleCreateCamera = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await apiFetch("/api/cameras", {
        method: "POST",
        body: JSON.stringify({
          camera_code: form.camera_code,
          name: form.name,
          location_id: Number(form.location_id),
          source_type: form.source_type,
          source_uri: form.source_uri,
          confidence_threshold: Number(form.confidence_threshold),
          entry_line_json: {
            x1: 0.1,
            y1: Number(form.line_y),
            x2: 0.9,
            y2: Number(form.line_y),
            entry_direction: form.entry_direction,
          },
        }),
      });
      setShowAdd(false);
      await loadData();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleStart = async (camId: number) => {
    try {
      await apiFetch(`/api/cameras/${camId}/start`, { method: "POST" });
      await loadData();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleStop = async (camId: number) => {
    try {
      await apiFetch(`/api/cameras/${camId}/stop`, { method: "POST" });
      await loadData();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleToggleHeatmap = async (camId: number) => {
    const next = !heatmapMap[camId];
    setHeatmapMap((m) => ({ ...m, [camId]: next }));
    await apiFetch(`/api/cameras/${camId}/heatmap-toggle?enabled=${next}`, { method: "POST" });
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingCam) return;
    try {
      await apiFetch(`/api/cameras/${editingCam.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: editingCam.name,
          location_id: editingCam.location_id,
          source_type: editingCam.source_type,
          source_uri: editingCam.source_uri,
          confidence_threshold: editingCam.confidence_threshold,
          entry_line_json: editingCam.entry_line_json,
        }),
      });
      setEditingCam(null);
      await loadData();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleDelete = async (camId: number) => {
    if (!confirm("Delete this camera?")) return;
    await apiFetch(`/api/cameras/${camId}`, { method: "DELETE" });
    await loadData();
  };

  const locName = (id: number) => locations.find((l) => l.id === id)?.name || "Unknown";

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white">Live AI Camera Monitoring</h1>
          <p className="text-xs text-slate-400">
            YOLO11 person detection, ByteTrack ID tracking, virtual entry/exit counting, and pose-assisted fall checks.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button onClick={handleDiscoverWebcams} disabled={discovering} className="soc-btn-secondary text-xs">
            <Usb className="w-3.5 h-3.5 text-cyan-400" />
            {discovering ? "Scanning USB..." : "Scan USB Webcams"}
          </button>
          {canConfigure && (
            <button onClick={() => setShowAdd(!showAdd)} className="soc-btn-primary text-xs">
              <Plus className="w-3.5 h-3.5" />
              Add Camera / RTSP
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-red-500/15 border border-red-500/40 text-red-300 text-xs">{error}</div>
      )}

      {webcams.length > 0 && (
        <div className="soc-panel p-4 border-cyan-500/30">
          <div className="text-xs font-semibold text-cyan-300 mb-2">Detected Local USB Webcams:</div>
          <div className="flex flex-wrap gap-2">
            {webcams.map((w) => (
              <button
                key={w.index}
                onClick={() => {
                  setForm((f) => ({ ...f, source_type: "WEBCAM", source_uri: w.uri }));
                  setShowAdd(true);
                }}
                className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 border border-slate-700"
              >
                {w.label} — Use Index {w.uri}
              </button>
            ))}
          </div>
        </div>
      )}

      {showAdd && canConfigure && (
        <form onSubmit={handleCreateCamera} className="soc-panel p-5 grid grid-cols-1 md:grid-cols-3 gap-4 border-cyan-500/30">
          <div>
            <label className="block text-xs text-slate-400 mb-1">Camera ID / Code</label>
            <input
              className="soc-input"
              required
              value={form.camera_code}
              onChange={(e) => setForm({ ...form, camera_code: e.target.value })}
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Camera Name</label>
            <input
              className="soc-input"
              required
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Assigned Location</label>
            <select
              className="soc-input"
              value={form.location_id}
              onChange={(e) => setForm({ ...form, location_id: Number(e.target.value) })}
            >
              {locations.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.name} ({l.category})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Source Type</label>
            <select
              className="soc-input"
              value={form.source_type}
              onChange={(e) => setForm({ ...form, source_type: e.target.value })}
            >
              <option value="WEBCAM">USB Webcam (Index 0, 1...)</option>
              <option value="IP_CAMERA">IP Camera (HTTP/MJPEG)</option>
              <option value="RTSP">RTSP Stream URL</option>
              <option value="VIDEO_FILE">Video File Path (MP4/AVI)</option>
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Source URI / Index</label>
            <input
              className="soc-input"
              required
              placeholder="0 or rtsp://user:pass@ip:554/stream"
              value={form.source_uri}
              onChange={(e) => setForm({ ...form, source_uri: e.target.value })}
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Confidence Threshold</label>
            <input
              type="number"
              step="0.05"
              min="0.15"
              max="0.95"
              className="soc-input"
              value={form.confidence_threshold}
              onChange={(e) => setForm({ ...form, confidence_threshold: Number(e.target.value) })}
            />
          </div>
          <div className="md:col-span-3 flex justify-end gap-2">
            <button type="button" onClick={() => setShowAdd(false)} className="soc-btn-secondary text-xs">
              Cancel
            </button>
            <button type="submit" className="soc-btn-primary text-xs">
              Save Camera
            </button>
          </div>
        </form>
      )}

      {editingCam && (
        <form onSubmit={handleSaveEdit} className="soc-panel p-5 grid grid-cols-1 md:grid-cols-4 gap-4 border-blue-500/40">
          <div className="md:col-span-4 text-sm font-semibold text-white">
            Configure {editingCam.camera_code}
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Name</label>
            <input
              className="soc-input"
              value={editingCam.name}
              onChange={(e) => setEditingCam({ ...editingCam, name: e.target.value })}
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Source URI</label>
            <input
              className="soc-input"
              value={editingCam.source_uri}
              onChange={(e) => setEditingCam({ ...editingCam, source_uri: e.target.value })}
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Entry Line Y (0.1 - 0.9)</label>
            <input
              type="number"
              step="0.05"
              min="0.1"
              max="0.9"
              className="soc-input"
              value={editingCam.entry_line_json?.y1 ?? 0.55}
              onChange={(e) => {
                const y = Number(e.target.value);
                setEditingCam({
                  ...editingCam,
                  entry_line_json: { ...editingCam.entry_line_json, y1: y, y2: y },
                });
              }}
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Entry Direction</label>
            <select
              className="soc-input"
              value={editingCam.entry_line_json?.entry_direction ?? "DOWN"}
              onChange={(e) =>
                setEditingCam({
                  ...editingCam,
                  entry_line_json: { ...editingCam.entry_line_json, entry_direction: e.target.value },
                })
              }
            >
              <option value="DOWN">DOWN (Top to Bottom = Entry)</option>
              <option value="UP">UP (Bottom to Top = Entry)</option>
            </select>
          </div>
          <div className="md:col-span-4 flex justify-end gap-2">
            <button type="button" onClick={() => setEditingCam(null)} className="soc-btn-secondary text-xs">
              Cancel
            </button>
            <button type="submit" className="soc-btn-primary text-xs">
              Apply Configuration
            </button>
          </div>
        </form>
      )}

      {/* Multi-Camera Grid */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        {cameras.map((cam) => {
          const tel = telemetryByCam[cam.id];
          const isOnline = cam.status === "ONLINE" || cam.is_monitoring;
          const heatOn = !!heatmapMap[cam.id];

          return (
            <div key={cam.id} className="soc-panel overflow-hidden flex flex-col">
              {/* Top Bar */}
              <div className="px-4 py-3 border-b border-slate-800 flex items-center justify-between gap-2 bg-[#080f1f]">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-bold text-cyan-400">{cam.camera_code}</span>
                    <span className="text-sm font-semibold text-white">{cam.name}</span>
                    <span
                      className={`px-2 py-0.5 text-[10px] font-bold rounded border ${
                        cam.status === "ONLINE"
                          ? "bg-emerald-500/20 text-emerald-400 border-emerald-500/40"
                          : cam.status === "CONNECTING"
                          ? "bg-cyan-500/20 text-cyan-300 border-cyan-500/40"
                          : cam.status === "STOPPED"
                          ? "bg-slate-700/40 text-slate-300 border-slate-600"
                          : "bg-red-500/20 text-red-400 border-red-500/40"
                      }`}
                    >
                      {cam.status}
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-400">
                    {locName(cam.location_id)} • {cam.source_type}: <span className="font-mono">{cam.source_uri}</span>
                  </div>
                </div>

                <div className="flex items-center gap-1.5">
                  {canControl && !isOnline && (
                    <button onClick={() => handleStart(cam.id)} className="soc-btn-primary text-xs px-3 py-1.5">
                      <Play className="w-3.5 h-3.5" />
                      Start AI
                    </button>
                  )}
                  {canControl && isOnline && (
                    <button
                      onClick={() => handleStop(cam.id)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-red-500/20 hover:bg-red-500/30 text-red-300 border border-red-500/40"
                    >
                      <Square className="w-3.5 h-3.5" />
                      Stop
                    </button>
                  )}
                  <button
                    onClick={() => handleToggleHeatmap(cam.id)}
                    title="Toggle Heatmap Overlay"
                    className={`p-1.5 rounded-lg border text-xs ${
                      heatOn
                        ? "bg-orange-500/20 border-orange-500/50 text-orange-300"
                        : "bg-slate-800 border-slate-700 text-slate-400 hover:text-white"
                    }`}
                  >
                    <Flame className="w-4 h-4" />
                  </button>
                  {canConfigure && (
                    <>
                      <button
                        onClick={() => setEditingCam(cam)}
                        className="p-1.5 rounded-lg bg-slate-800 border border-slate-700 text-slate-400 hover:text-white"
                      >
                        <Settings2 className="w-4 h-4" />
                      </button>
                      <button
                        onClick={() => handleDelete(cam.id)}
                        className="p-1.5 rounded-lg bg-slate-800 border border-slate-700 text-slate-400 hover:text-red-400"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </>
                  )}
                </div>
              </div>

              {/* Video Viewport */}
              <div className="relative bg-black aspect-video flex items-center justify-center">
                {cam.status === "ONLINE" || cam.is_monitoring ? (
                  <img
                    src={getCameraStreamUrl(cam.id, false)}
                    alt={`${cam.camera_code} live AI stream`}
                    className="w-full h-full object-contain"
                  />
                ) : (
                  <div className="text-center p-6 space-y-2">
                    <Video className="w-10 h-10 text-slate-600 mx-auto" />
                    <div className="text-xs text-slate-400">
                      {cam.last_error ? (
                        <span className="text-red-400">{cam.last_error}</span>
                      ) : (
                        "Camera monitoring is stopped. Click 'Start AI' to activate YOLO11 detection."
                      )}
                    </div>
                  </div>
                )}
              </div>

              {/* Real-Time Detection Metrics Footer */}
              <div className="p-4 grid grid-cols-2 sm:grid-cols-4 gap-3 bg-[#080f1f] border-t border-slate-800 text-xs">
                <div>
                  <div className="text-slate-400 text-[11px]">People Detected</div>
                  <div className="text-base font-bold text-cyan-400 flex items-center gap-1">
                    <Users className="w-3.5 h-3.5" />
                    {tel?.people_detected ?? 0}
                  </div>
                </div>
                <div>
                  <div className="text-slate-400 text-[11px]">Entries / Exits</div>
                  <div className="text-sm font-semibold text-white">
                    <span className="text-emerald-400">+{tel?.entries_today ?? 0}</span> /{" "}
                    <span className="text-blue-400">-{tel?.exits_today ?? 0}</span>
                  </div>
                </div>
                <div>
                  <div className="text-slate-400 text-[11px]">Crowd Density</div>
                  <div className="text-sm font-semibold text-white">
                    {(tel?.crowd_density_psm ?? 0).toFixed(2)} p/m²
                  </div>
                </div>
                <div>
                  <div className="text-slate-400 text-[11px]">Risk &amp; Last Updated</div>
                  <div className="flex items-center gap-1.5">
                    <span
                      className={`font-bold ${
                        tel?.risk_level === "CRITICAL"
                          ? "text-red-400"
                          : tel?.risk_level === "HIGH"
                          ? "text-orange-400"
                          : tel?.risk_level === "MODERATE"
                          ? "text-yellow-400"
                          : "text-emerald-400"
                      }`}
                    >
                      {tel?.risk_level ?? "NORMAL"}
                    </span>
                    <span className="text-[10px] text-slate-500">
                      {tel?.last_updated
                        ? new Date(tel.last_updated).toLocaleTimeString()
                        : cam.last_frame_at
                        ? new Date(cam.last_frame_at).toLocaleTimeString()
                        : "—"}
                    </span>
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
