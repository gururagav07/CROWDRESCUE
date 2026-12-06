import React, { useEffect, useState } from "react";
import { Download, FileSpreadsheet, FileText } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiFetch, downloadWithAuth } from "../services/api";

export const AnalyticsPage: React.FC = () => {
  const [rangeMode, setRangeMode] = useState<"hourly" | "daily" | "weekly" | "monthly">("daily");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [data, setData] = useState<any>(null);

  const loadAnalytics = async () => {
    const params = new URLSearchParams({ range_mode: rangeMode });
    if (startDate) params.set("start_date", startDate);
    if (endDate) params.set("end_date", endDate);
    const res = await apiFetch(`/api/analytics/overview?${params.toString()}`);
    setData(res);
  };

  useEffect(() => {
    loadAnalytics();
  }, [rangeMode, startDate, endDate]);

  const handleExport = async (fmt: "csv" | "pdf" | "xlsx") => {
    const params = new URLSearchParams({ format: fmt });
    if (startDate) params.set("start_date", startDate);
    if (endDate) params.set("end_date", endDate);
    await downloadWithAuth(`/api/analytics/export?${params.toString()}`, `crowdrescue_report.${fmt}`);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Analytics &amp; Operational Reports</h1>
          <p className="text-xs text-slate-400">
            Historical occupancy, entry/exit flows, emergency frequency, false alert rates, and camera uptime.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex rounded-lg overflow-hidden border border-slate-700">
            {(["hourly", "daily", "weekly", "monthly"] as const).map((m) => (
              <button
                key={m}
                onClick={() => setRangeMode(m)}
                className={`px-3 py-1.5 text-xs capitalize ${
                  rangeMode === m ? "bg-cyan-500 text-slate-950 font-semibold" : "bg-slate-900 text-slate-300"
                }`}
              >
                {m}
              </button>
            ))}
          </div>

          <input type="date" className="soc-input w-36 text-xs" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
          <input type="date" className="soc-input w-36 text-xs" value={endDate} onChange={(e) => setEndDate(e.target.value)} />

          <button onClick={() => handleExport("pdf")} className="soc-btn-secondary text-xs">
            <FileText className="w-3.5 h-3.5 text-red-400" /> PDF
          </button>
          <button onClick={() => handleExport("csv")} className="soc-btn-secondary text-xs">
            <Download className="w-3.5 h-3.5 text-cyan-400" /> CSV
          </button>
          <button onClick={() => handleExport("xlsx")} className="soc-btn-secondary text-xs">
            <FileSpreadsheet className="w-3.5 h-3.5 text-emerald-400" /> Excel
          </button>
        </div>
      </div>

      {data && (
        <>
          <div className="grid grid-cols-2 md:grid-cols-6 gap-4">
            <div className="soc-panel p-4">
              <div className="text-xs text-slate-400">Peak Occupancy</div>
              <div className="text-xl font-bold text-cyan-400">{data.summary.peak_occupancy}</div>
            </div>
            <div className="soc-panel p-4">
              <div className="text-xs text-slate-400">Avg Occupancy</div>
              <div className="text-xl font-bold text-white">{data.summary.average_occupancy}</div>
            </div>
            <div className="soc-panel p-4">
              <div className="text-xs text-slate-400">Total Entries</div>
              <div className="text-xl font-bold text-emerald-400">{data.summary.total_entries}</div>
            </div>
            <div className="soc-panel p-4">
              <div className="text-xs text-slate-400">Total Exits</div>
              <div className="text-xl font-bold text-blue-400">{data.summary.total_exits}</div>
            </div>
            <div className="soc-panel p-4">
              <div className="text-xs text-slate-400">Emergencies</div>
              <div className="text-xl font-bold text-orange-400">{data.summary.total_emergencies}</div>
            </div>
            <div className="soc-panel p-4">
              <div className="text-xs text-slate-400">False Alert Rate</div>
              <div className="text-xl font-bold text-slate-200">{data.summary.false_alert_rate_pct}%</div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="soc-panel p-5">
              <h3 className="text-sm font-semibold text-white mb-4">Entry vs Exit &amp; Peak Occupancy</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.time_series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="bucket" stroke="#64748b" fontSize={11} />
                    <YAxis stroke="#64748b" fontSize={11} />
                    <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#1e293b", fontSize: "12px" }} />
                    <Legend />
                    <Bar dataKey="peak_occupancy" name="Peak Occupancy" fill="#06b6d4" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="entries" name="Entries" fill="#22c55e" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="exits" name="Exits" fill="#3b82f6" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="soc-panel p-5">
              <h3 className="text-sm font-semibold text-white mb-4">Emergency Frequency by Type</h3>
              <div className="h-64">
                {data.emergency_frequency.length === 0 ? (
                  <div className="h-full flex items-center justify-center text-xs text-slate-500">
                    No emergencies recorded in selected date range.
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.emergency_frequency}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="type" stroke="#64748b" fontSize={10} />
                      <YAxis stroke="#64748b" fontSize={11} />
                      <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#1e293b", fontSize: "12px" }} />
                      <Bar dataKey="count" name="Incidents" fill="#ef4444" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </div>
            </div>
          </div>

          <div className="soc-panel p-5">
            <h3 className="text-sm font-semibold text-white mb-3">Camera Uptime &amp; Connectivity</h3>
            <table className="w-full text-xs text-left">
              <thead className="text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-2">Camera</th>
                  <th className="py-2">Name</th>
                  <th className="py-2">Status</th>
                  <th className="py-2">Session Uptime</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {data.camera_uptime.map((c: any) => (
                  <tr key={c.camera_code}>
                    <td className="py-2 font-mono text-cyan-400">{c.camera_code}</td>
                    <td className="py-2 text-white">{c.name}</td>
                    <td className="py-2">{c.status}</td>
                    <td className="py-2">{Math.round(c.uptime_seconds)}s</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
};
