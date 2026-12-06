import React from "react";
import {
  Activity,
  AlertOctagon,
  AlertTriangle,
  BellRing,
  Camera,
  CheckCircle2,
  MapPin,
  ShieldAlert,
  Users,
  Wifi,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { DashboardSummary } from "../types";

interface DashboardPageProps {
  summary: DashboardSummary | null;
  onNavigate: (tab: any) => void;
}

const riskBadge = (level: string) => {
  switch (level) {
    case "CRITICAL":
      return "bg-red-500/20 text-red-400 border-red-500/40";
    case "HIGH":
      return "bg-orange-500/20 text-orange-400 border-orange-500/40";
    case "MODERATE":
      return "bg-yellow-500/20 text-yellow-300 border-yellow-500/40";
    default:
      return "bg-emerald-500/20 text-emerald-400 border-emerald-500/40";
  }
};

export const DashboardPage: React.FC<DashboardPageProps> = ({ summary, onNavigate }) => {
  if (!summary) {
    return (
      <div className="flex items-center justify-center h-64 text-slate-400 text-sm">
        Loading real-time operations telemetry...
      </div>
    );
  }

  const { kpis, zone_risk_distribution, density_series, emergency_timeline, recent_notifications, cameras_live } =
    summary;

  const statCards = [
    {
      label: "Total People Detected",
      value: kpis.total_people_detected,
      sub: `Live across ${kpis.active_cameras} active cam(s)`,
      icon: <Users className="w-5 h-5 text-cyan-400" />,
      accent: "border-cyan-500/30",
    },
    {
      label: "Active Cameras",
      value: `${kpis.active_cameras} / ${kpis.total_cameras}`,
      sub: `${kpis.connectivity.online} online • ${kpis.connectivity.offline} offline`,
      icon: <Camera className="w-5 h-5 text-blue-400" />,
      accent: "border-blue-500/30",
    },
    {
      label: "Total Monitored Zones",
      value: kpis.total_monitored_zones,
      sub: `${kpis.normal_zones} normal • ${kpis.warning_zones} warning • ${kpis.critical_zones} critical`,
      icon: <MapPin className="w-5 h-5 text-indigo-400" />,
      accent: "border-indigo-500/30",
    },
    {
      label: "Normal Zones",
      value: kpis.normal_zones,
      sub: "Operating within safe density",
      icon: <CheckCircle2 className="w-5 h-5 text-emerald-400" />,
      accent: "border-emerald-500/30",
    },
    {
      label: "Warning Zones",
      value: kpis.warning_zones,
      sub: "Elevated / moderate density",
      icon: <AlertTriangle className="w-5 h-5 text-yellow-400" />,
      accent: "border-yellow-500/30",
    },
    {
      label: "Critical Zones",
      value: kpis.critical_zones,
      sub: "High or critical congestion",
      icon: <AlertOctagon className="w-5 h-5 text-red-400" />,
      accent: "border-red-500/40",
    },
    {
      label: "Active Emergencies",
      value: kpis.active_emergencies,
      sub: `${kpis.alerts_today} total alerts today`,
      icon: <ShieldAlert className="w-5 h-5 text-red-400" />,
      accent: kpis.active_emergencies > 0 ? "border-red-500/60 bg-red-950/20" : "border-slate-800",
    },
    {
      label: "Average Crowd Density",
      value: `${kpis.average_crowd_density.toFixed(2)} p/m²`,
      sub: `Occupancy ${kpis.occupancy_pct}% of ${kpis.total_capacity}`,
      icon: <Activity className="w-5 h-5 text-cyan-400" />,
      accent: "border-cyan-500/30",
    },
  ];

  return (
    <div className="space-y-6">
      {/* Header Row */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight">Live Command Dashboard</h1>
          <p className="text-xs text-slate-400">
            Real-time AI crowd intelligence sourced directly from active camera streams &amp; PostgreSQL/SQLite persistence.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs flex items-center gap-2">
            <Wifi className={`w-3.5 h-3.5 ${kpis.connectivity.online > 0 ? "text-emerald-400" : "text-slate-400"}`} />
            <span className="text-slate-300">
              Connectivity: <strong>{kpis.connectivity.online}</strong> Online /{" "}
              <strong>{kpis.connectivity.stopped}</strong> Stopped /{" "}
              <strong className={kpis.connectivity.offline > 0 ? "text-red-400" : ""}>{kpis.connectivity.offline}</strong> Offline
            </span>
          </div>
          <button onClick={() => onNavigate("cameras")} className="soc-btn-primary text-xs">
            <Camera className="w-3.5 h-3.5" />
            Manage Cameras
          </button>
        </div>
      </div>

      {/* 8+ KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {statCards.map((c) => (
          <div key={c.label} className={`soc-panel p-4 border ${c.accent} transition hover:border-cyan-500/50`}>
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-medium text-slate-400">{c.label}</span>
              <div className="p-2 rounded-lg bg-slate-900/90 border border-slate-800">{c.icon}</div>
            </div>
            <div className="text-2xl font-bold text-white tracking-tight">{c.value}</div>
            <div className="text-[11px] text-slate-400 mt-1">{c.sub}</div>
          </div>
        ))}
      </div>

      {/* People Counting Live Summary Bar */}
      <div className="soc-panel p-5 border border-cyan-500/20">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <h2 className="text-sm font-semibold text-white">Intelligent People Counting Summary (Today)</h2>
            <p className="text-xs text-slate-400">
              Computed from ByteTrack tracking IDs crossing configured virtual entry/exit lines.
            </p>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-4 text-center">
            <div className="bg-slate-900/80 px-4 py-2 rounded-lg border border-slate-800">
              <div className="text-[11px] text-slate-400">Current Occupancy</div>
              <div className="text-lg font-bold text-cyan-400">{kpis.total_people_detected}</div>
            </div>
            <div className="bg-slate-900/80 px-4 py-2 rounded-lg border border-slate-800">
              <div className="text-[11px] text-slate-400">Total Entries</div>
              <div className="text-lg font-bold text-emerald-400">{kpis.entries_today}</div>
            </div>
            <div className="bg-slate-900/80 px-4 py-2 rounded-lg border border-slate-800">
              <div className="text-[11px] text-slate-400">Total Exits</div>
              <div className="text-lg font-bold text-blue-400">{kpis.exits_today}</div>
            </div>
            <div className="bg-slate-900/80 px-4 py-2 rounded-lg border border-slate-800">
              <div className="text-[11px] text-slate-400">Max Capacity</div>
              <div className="text-lg font-bold text-slate-200">{kpis.total_capacity}</div>
            </div>
            <div className="bg-slate-900/80 px-4 py-2 rounded-lg border border-slate-800">
              <div className="text-[11px] text-slate-400">Occupancy %</div>
              <div className="text-lg font-bold text-amber-400">{kpis.occupancy_pct}%</div>
            </div>
          </div>
        </div>
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="soc-panel p-5 lg:col-span-2">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-sm font-semibold text-white">Real-Time Crowd Density &amp; People Flow</h3>
              <p className="text-xs text-slate-400">Live occupancy and risk score samples from active cameras</p>
            </div>
          </div>
          <div className="h-64">
            {density_series.length === 0 ? (
              <div className="h-full flex items-center justify-center text-xs text-slate-500">
                Start a camera stream in Live AI Cameras to record real-time crowd telemetry.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={density_series}>
                  <defs>
                    <linearGradient id="peopleGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#06b6d4" stopOpacity={0.45} />
                      <stop offset="95%" stopColor="#06b6d4" stopOpacity={0.0} />
                    </linearGradient>
                    <linearGradient id="riskGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#f97316" stopOpacity={0.35} />
                      <stop offset="95%" stopColor="#f97316" stopOpacity={0.0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="time" stroke="#64748b" fontSize={11} />
                  <YAxis stroke="#64748b" fontSize={11} />
                  <Tooltip
                    contentStyle={{ backgroundColor: "#0f172a", borderColor: "#1e293b", fontSize: "12px" }}
                  />
                  <Area type="monotone" dataKey="people" name="People Detected" stroke="#06b6d4" fill="url(#peopleGrad)" strokeWidth={2} />
                  <Area type="monotone" dataKey="risk_score" name="Risk Score" stroke="#f97316" fill="url(#riskGrad)" strokeWidth={2} />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="soc-panel p-5">
          <h3 className="text-sm font-semibold text-white mb-1">Zone Risk Distribution</h3>
          <p className="text-xs text-slate-400 mb-3">Live status across {kpis.total_monitored_zones} zones</p>
          <div className="h-52">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={zone_risk_distribution}
                  dataKey="value"
                  nameKey="name"
                  innerRadius={48}
                  outerRadius={76}
                  paddingAngle={4}
                >
                  {zone_risk_distribution.map((entry) => (
                    <Cell key={entry.name} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#1e293b", fontSize: "12px" }} />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="flex justify-around text-xs pt-2 border-t border-slate-800">
            {zone_risk_distribution.map((z) => (
              <div key={z.name} className="flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: z.color }} />
                <span className="text-slate-300">
                  {z.name}: <strong>{z.value}</strong>
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Bottom Grid: Cameras Live + Emergency Timeline + Notifications */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        {/* Camera Connectivity */}
        <div className="soc-panel p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-white">Camera Status Matrix</h3>
            <button onClick={() => onNavigate("cameras")} className="text-xs text-cyan-400 hover:underline">
              View All
            </button>
          </div>
          <div className="space-y-2.5">
            {cameras_live.map((cam) => (
              <div key={cam.id} className="p-3 rounded-lg bg-slate-900/80 border border-slate-800 flex items-center justify-between">
                <div>
                  <div className="text-xs font-semibold text-white flex items-center gap-2">
                    <span className="font-mono text-cyan-400">{cam.camera_code}</span>
                    {cam.name}
                  </div>
                  <div className="text-[11px] text-slate-400">{cam.location}</div>
                </div>
                <div className="text-right">
                  <span
                    className={`inline-block px-2 py-0.5 text-[10px] font-bold rounded border ${
                      cam.status === "ONLINE"
                        ? "bg-emerald-500/20 text-emerald-400 border-emerald-500/40"
                        : cam.status === "STOPPED"
                        ? "bg-slate-700/40 text-slate-300 border-slate-600"
                        : "bg-red-500/20 text-red-400 border-red-500/40"
                    }`}
                  >
                    {cam.status}
                  </span>
                  <div className="text-[11px] text-slate-300 mt-1">
                    {cam.people_detected} ppl • {cam.crowd_density_psm.toFixed(2)}/m²
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Emergency Activity Timeline */}
        <div className="soc-panel p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-white">Emergency Activity Timeline</h3>
            <button onClick={() => onNavigate("emergencies")} className="text-xs text-cyan-400 hover:underline">
              Manage
            </button>
          </div>
          {emergency_timeline.length === 0 ? (
            <div className="text-xs text-slate-500 py-10 text-center">
              No emergency events recorded. System operating normally.
            </div>
          ) : (
            <div className="space-y-2.5 max-h-72 overflow-y-auto pr-1">
              {emergency_timeline.map((ev) => (
                <div key={ev.id} className="p-3 rounded-lg bg-slate-900/80 border border-slate-800 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className={`px-2 py-0.5 text-[10px] font-bold rounded border ${riskBadge(ev.severity)}`}>
                      {ev.severity} • {ev.alert_type}
                    </span>
                    <span className="text-[10px] text-slate-400">
                      {new Date(ev.detected_at).toLocaleTimeString()}
                    </span>
                  </div>
                  <div className="text-xs font-medium text-slate-100">{ev.title}</div>
                  <div className="text-[11px] text-slate-400 flex justify-between">
                    <span>
                      {ev.location} ({ev.camera})
                    </span>
                    <span className="text-cyan-400 font-mono">{ev.status}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Recent Notifications */}
        <div className="soc-panel p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <BellRing className="w-4 h-4 text-cyan-400" />
              Recent Notifications
            </h3>
          </div>
          {recent_notifications.length === 0 ? (
            <div className="text-xs text-slate-500 py-10 text-center">
              No notifications dispatched yet.
            </div>
          ) : (
            <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
              {recent_notifications.map((n) => (
                <div key={n.id} className="p-2.5 rounded-lg bg-slate-900/80 border border-slate-800 text-xs">
                  <div className="flex items-center justify-between mb-1">
                    <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-cyan-300">
                      {n.channel}
                    </span>
                    <span
                      className={`text-[10px] font-bold ${
                        n.status === "DELIVERED" || n.status === "SENT"
                          ? "text-emerald-400"
                          : n.status === "NOT_CONFIGURED"
                          ? "text-amber-400"
                          : "text-red-400"
                      }`}
                    >
                      {n.status}
                    </span>
                  </div>
                  <div className="text-slate-200 truncate">{n.subject}</div>
                  <div className="text-[11px] text-slate-400 truncate">To: {n.recipient}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
