import React, { useEffect, useState } from "react";
import { Building2, MapPin, Plus, Trash2 } from "lucide-react";
import { apiFetch, getCameraFrameUrl } from "../services/api";
import { Camera, Location, MonitoringZone } from "../types";
import { useAuth } from "../context/AuthContext";

const LOCATION_CATEGORIES = [
  "Railway Station",
  "Airport",
  "Shopping Mall",
  "Stadium",
  "Temple",
  "Festival",
  "College",
  "Public Gathering",
  "Hospital",
  "Bus Terminal",
];

export const ZonesPage: React.FC = () => {
  const { hasRole } = useAuth();
  const canEdit = hasRole("SUPER_ADMIN", "ADMINISTRATOR");

  const [locations, setLocations] = useState<Location[]>([]);
  const [zones, setZones] = useState<MonitoringZone[]>([]);
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [showLocForm, setShowLocForm] = useState(false);
  const [showZoneForm, setShowZoneForm] = useState(false);
  const [polyPoints, setPolyPoints] = useState<number[][]>([
    [0.1, 0.1],
    [0.9, 0.1],
    [0.9, 0.9],
    [0.1, 0.9],
  ]);

  const [locForm, setLocForm] = useState({
    name: "",
    category: "Railway Station",
    address_summary: "",
    total_capacity: 500,
  });

  const [zoneForm, setZoneForm] = useState({
    zone_code: "ZONE_D",
    name: "Zone D - Platform",
    location_id: 1,
    camera_id: "",
    area_sqm: 100,
    max_capacity: 200,
    density_warning_threshold: 1.5,
    density_high_threshold: 2.5,
    density_critical_threshold: 4.0,
  });

  const loadData = async () => {
    const [locs, zns, cams] = await Promise.all([
      apiFetch<Location[]>("/api/locations"),
      apiFetch<MonitoringZone[]>("/api/zones"),
      apiFetch<Camera[]>("/api/cameras"),
    ]);
    setLocations(locs);
    setZones(zns);
    setCameras(cams);
    if (locs.length > 0 && !locs.some((l) => l.id === zoneForm.location_id)) {
      setZoneForm((f) => ({ ...f, location_id: locs[0].id }));
    }
  };

  useEffect(() => {
    loadData();
    const id = setInterval(loadData, 5000);
    return () => clearInterval(id);
  }, []);

  const handleAddLocation = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/api/locations", {
      method: "POST",
      body: JSON.stringify({ ...locForm, total_capacity: Number(locForm.total_capacity) }),
    });
    setShowLocForm(false);
    setLocForm({ name: "", category: "Railway Station", address_summary: "", total_capacity: 500 });
    await loadData();
  };

  const handleAddZone = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/api/zones", {
      method: "POST",
      body: JSON.stringify({
        ...zoneForm,
        location_id: Number(zoneForm.location_id),
        camera_id: zoneForm.camera_id ? Number(zoneForm.camera_id) : null,
        area_sqm: Number(zoneForm.area_sqm),
        max_capacity: Number(zoneForm.max_capacity),
        polygon_json: polyPoints.length >= 3 ? polyPoints : [[0.05, 0.1], [0.95, 0.1], [0.95, 0.95], [0.05, 0.95]],
      }),
    });
    setShowZoneForm(false);
    await loadData();
  };

  const handleCanvasClick = (e: React.MouseEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = Math.max(0, Math.min(1, Number(((e.clientX - rect.left) / rect.width).toFixed(3))));
    const y = Math.max(0, Math.min(1, Number(((e.clientY - rect.top) / rect.height).toFixed(3))));
    setPolyPoints((pts) => (pts.length >= 8 ? [[x, y]] : [...pts, [x, y]]));
  };

  const locName = (id: number) => locations.find((l) => l.id === id)?.name || "";
  const camCode = (id: number | null) => cameras.find((c) => c.id === id)?.camera_code || "Unassigned";

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white">Monitoring Zones &amp; Public Locations</h1>
          <p className="text-xs text-slate-400">
            Configure railway stations, airports, stadiums, malls, and custom polygon-based camera zones.
          </p>
        </div>
        {canEdit && (
          <div className="flex gap-2">
            <button onClick={() => setShowLocForm(!showLocForm)} className="soc-btn-secondary text-xs">
              <Building2 className="w-3.5 h-3.5 text-cyan-400" />
              Add Location
            </button>
            <button onClick={() => setShowZoneForm(!showZoneForm)} className="soc-btn-primary text-xs">
              <Plus className="w-3.5 h-3.5" />
              Create Polygon Zone
            </button>
          </div>
        )}
      </div>

      {showLocForm && (
        <form onSubmit={handleAddLocation} className="soc-panel p-5 grid grid-cols-1 md:grid-cols-4 gap-4 border-cyan-500/30">
          <input
            className="soc-input"
            required
            placeholder="Location Name (e.g., Terminal 2)"
            value={locForm.name}
            onChange={(e) => setLocForm({ ...locForm, name: e.target.value })}
          />
          <select
            className="soc-input"
            value={locForm.category}
            onChange={(e) => setLocForm({ ...locForm, category: e.target.value })}
          >
            {LOCATION_CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <input
            className="soc-input"
            placeholder="Area / Sector Summary"
            value={locForm.address_summary}
            onChange={(e) => setLocForm({ ...locForm, address_summary: e.target.value })}
          />
          <div className="flex gap-2">
            <input
              type="number"
              className="soc-input"
              value={locForm.total_capacity}
              onChange={(e) => setLocForm({ ...locForm, total_capacity: Number(e.target.value) })}
            />
            <button type="submit" className="soc-btn-primary text-xs shrink-0">
              Save
            </button>
          </div>
        </form>
      )}

      {showZoneForm && (
        <form onSubmit={handleAddZone} className="soc-panel p-5 grid grid-cols-1 lg:grid-cols-2 gap-6 border-cyan-500/30">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-slate-400 mb-1">Zone Code</label>
              <input
                className="soc-input"
                required
                value={zoneForm.zone_code}
                onChange={(e) => setZoneForm({ ...zoneForm, zone_code: e.target.value })}
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Zone Name</label>
              <input
                className="soc-input"
                required
                value={zoneForm.name}
                onChange={(e) => setZoneForm({ ...zoneForm, name: e.target.value })}
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Location</label>
              <select
                className="soc-input"
                value={zoneForm.location_id}
                onChange={(e) => setZoneForm({ ...zoneForm, location_id: Number(e.target.value) })}
              >
                {locations.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Assigned Camera</label>
              <select
                className="soc-input"
                value={zoneForm.camera_id}
                onChange={(e) => setZoneForm({ ...zoneForm, camera_id: e.target.value })}
              >
                <option value="">None</option>
                {cameras.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.camera_code} – {c.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Area (m²)</label>
              <input
                type="number"
                className="soc-input"
                value={zoneForm.area_sqm}
                onChange={(e) => setZoneForm({ ...zoneForm, area_sqm: Number(e.target.value) })}
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Max Capacity</label>
              <input
                type="number"
                className="soc-input"
                value={zoneForm.max_capacity}
                onChange={(e) => setZoneForm({ ...zoneForm, max_capacity: Number(e.target.value) })}
              />
            </div>
            <div className="sm:col-span-2 flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setPolyPoints([])} className="soc-btn-secondary text-xs">
                Clear Polygon
              </button>
              <button type="submit" className="soc-btn-primary text-xs">
                Save Monitoring Zone
              </button>
            </div>
          </div>

          {/* Interactive Polygon Drawer */}
          <div className="space-y-2">
            <div className="text-xs text-slate-300 flex justify-between">
              <span>Click on preview canvas to plot custom zone polygon vertices ({polyPoints.length} pts):</span>
            </div>
            <div className="relative aspect-video bg-slate-950 rounded-lg border border-slate-700 overflow-hidden">
              {zoneForm.camera_id && (
                <img
                  src={getCameraFrameUrl(Number(zoneForm.camera_id), false, Date.now())}
                  onError={(e) => ((e.target as HTMLImageElement).style.display = "none")}
                  alt="Zone camera preview"
                  className="absolute inset-0 w-full h-full object-cover opacity-60 pointer-events-none"
                />
              )}
              <svg
                viewBox="0 0 100 100"
                preserveAspectRatio="none"
                onClick={handleCanvasClick}
                className="absolute inset-0 w-full h-full cursor-crosshair"
              >
                {polyPoints.length >= 2 && (
                  <polygon
                    points={polyPoints.map((p) => `${p[0] * 100},${p[1] * 100}`).join(" ")}
                    fill="rgba(6, 182, 212, 0.25)"
                    stroke="#06b6d4"
                    strokeWidth="0.8"
                  />
                )}
                {polyPoints.map((p, i) => (
                  <circle key={i} cx={p[0] * 100} cy={p[1] * 100} r="1.6" fill="#22d3ee" />
                ))}
              </svg>
            </div>
          </div>
        </form>
      )}

      {/* Locations Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {locations.map((loc) => (
          <div key={loc.id} className="soc-panel p-4 space-y-1">
            <div className="flex items-center justify-between">
              <span className="text-[10px] uppercase tracking-wider px-2 py-0.5 rounded bg-blue-500/20 text-blue-300">
                {loc.category}
              </span>
              <span className="text-xs text-slate-400">Cap: {loc.total_capacity}</span>
            </div>
            <div className="text-base font-semibold text-white pt-1">{loc.name}</div>
            <div className="text-xs text-slate-400">{loc.address_summary}</div>
          </div>
        ))}
      </div>

      {/* Zones Table */}
      <div className="soc-panel p-5 overflow-x-auto">
        <h2 className="text-sm font-semibold text-white mb-3 flex items-center gap-2">
          <MapPin className="w-4 h-4 text-cyan-400" />
          Configured Monitoring Zones
        </h2>
        <table className="w-full text-xs text-left">
          <thead className="text-slate-400 border-b border-slate-800">
            <tr>
              <th className="py-2">Zone ID</th>
              <th className="py-2">Name</th>
              <th className="py-2">Location</th>
              <th className="py-2">Area (m²)</th>
              <th className="py-2">Occupancy / Max</th>
              <th className="py-2">Density</th>
              <th className="py-2">Risk Level</th>
              <th className="py-2">Camera</th>
              <th className="py-2"></th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800">
            {zones.map((z) => (
              <tr key={z.id}>
                <td className="py-2.5 font-mono text-cyan-400">{z.zone_code}</td>
                <td className="py-2.5 text-white font-medium">{z.name}</td>
                <td className="py-2.5 text-slate-300">{locName(z.location_id)}</td>
                <td className="py-2.5">{z.area_sqm} m²</td>
                <td className="py-2.5">
                  <strong>{z.current_occupancy}</strong> / {z.max_capacity}
                </td>
                <td className="py-2.5">{z.current_density.toFixed(2)} p/m²</td>
                <td className="py-2.5 font-bold">
                  <span
                    className={
                      z.risk_level === "CRITICAL"
                        ? "text-red-400"
                        : z.risk_level === "HIGH"
                        ? "text-orange-400"
                        : z.risk_level === "MODERATE"
                        ? "text-yellow-400"
                        : "text-emerald-400"
                    }
                  >
                    {z.risk_level}
                  </span>
                </td>
                <td className="py-2.5 font-mono text-slate-300">{camCode(z.camera_id)}</td>
                <td className="py-2.5 text-right">
                  {canEdit && (
                    <button
                      onClick={async () => {
                        await apiFetch(`/api/zones/${z.id}`, { method: "DELETE" });
                        await loadData();
                      }}
                      className="text-slate-400 hover:text-red-400"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
