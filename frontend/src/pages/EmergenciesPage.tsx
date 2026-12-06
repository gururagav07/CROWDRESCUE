import React, { useEffect, useState } from "react";
import { Check, Eye, Mail, Plus, ShieldAlert, Trash2, Users } from "lucide-react";
import { apiFetch, getCameraFrameUrl } from "../services/api";
import { AlertRecipient, EmergencyAlert, Location, ResponseTeam } from "../types";
import { useAuth } from "../context/AuthContext";

export const EmergenciesPage: React.FC = () => {
  const { hasRole } = useAuth();
  const canManageConfig = hasRole("SUPER_ADMIN", "ADMINISTRATOR");

  const [alerts, setAlerts] = useState<EmergencyAlert[]>([]);
  const [teams, setTeams] = useState<ResponseTeam[]>([]);
  const [recipients, setRecipients] = useState<AlertRecipient[]>([]);
  const [locations, setLocations] = useState<Location[]>([]);
  const [statusFilter, setStatusFilter] = useState<string>("OPEN");
  const [selectedTeamMap, setSelectedTeamMap] = useState<Record<number, number>>({});
  const [activeTab, setActiveTab] = useState<"alerts" | "recipients" | "teams">("alerts");

  const [recForm, setRecForm] = useState({
    name: "",
    role_label: "Duty Officer",
    email: "",
    phone: "",
    min_severity: "HIGH",
    notify_email: true,
    notify_sms: false,
    location_id: "",
  });

  const loadAll = async () => {
    const [a, t, r, l] = await Promise.all([
      apiFetch<EmergencyAlert[]>("/api/alerts?limit=150"),
      apiFetch<ResponseTeam[]>("/api/teams"),
      apiFetch<AlertRecipient[]>("/api/recipients"),
      apiFetch<Location[]>("/api/locations"),
    ]);
    setAlerts(a);
    setTeams(t);
    setRecipients(r);
    setLocations(l);
  };

  useEffect(() => {
    loadAll();
    const id = setInterval(loadAll, 4000);
    return () => clearInterval(id);
  }, []);

  const handleAction = async (alertId: number, status: string, teamId?: number) => {
    await apiFetch(`/api/alerts/${alertId}/action`, {
      method: "POST",
      body: JSON.stringify({
        status,
        assigned_team_id: teamId || selectedTeamMap[alertId] || null,
      }),
    });
    await loadAll();
  };

  const handleAddRecipient = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/api/recipients", {
      method: "POST",
      body: JSON.stringify({
        ...recForm,
        location_id: recForm.location_id ? Number(recForm.location_id) : null,
      }),
    });
    setRecForm({
      name: "",
      role_label: "Duty Officer",
      email: "",
      phone: "",
      min_severity: "HIGH",
      notify_email: true,
      notify_sms: false,
      location_id: "",
    });
    await loadAll();
  };

  const filteredAlerts = alerts.filter((a) => {
    if (statusFilter === "OPEN") return !["RESOLVED", "FALSE_ALARM"].includes(a.status);
    if (statusFilter === "HISTORY") return ["RESOLVED", "FALSE_ALARM"].includes(a.status);
    return true;
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white">Emergency Management Center</h1>
          <p className="text-xs text-slate-400">
            Review active incidents, dispatch response teams, verify AI detections, and manage alert recipients.
          </p>
        </div>
        <div className="flex gap-2">
          {(["alerts", "recipients", "teams"] as const).map((t) => (
            <button
              key={t}
              onClick={() => setActiveTab(t)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium capitalize transition ${
                activeTab === t ? "bg-cyan-500 text-slate-950 font-semibold" : "bg-slate-800 text-slate-300"
              }`}
            >
              {t === "alerts" ? "Incidents & Alerts" : t === "recipients" ? "Alert Recipients" : "Response Teams"}
            </button>
          ))}
        </div>
      </div>

      {activeTab === "alerts" && (
        <>
          <div className="flex gap-2">
            {[
              { id: "OPEN", label: "Active & Open" },
              { id: "HISTORY", label: "Resolved / Closed History" },
              { id: "ALL", label: "All Incidents" },
            ].map((f) => (
              <button
                key={f.id}
                onClick={() => setStatusFilter(f.id)}
                className={`px-3 py-1.5 rounded-lg text-xs border ${
                  statusFilter === f.id
                    ? "bg-blue-500/20 border-blue-500/50 text-blue-300"
                    : "bg-slate-900 border-slate-800 text-slate-400"
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>

          {filteredAlerts.length === 0 ? (
            <div className="soc-panel p-10 text-center text-xs text-slate-500">
              No matching incidents in this view.
            </div>
          ) : (
            <div className="space-y-4">
              {filteredAlerts.map((a) => (
                <div key={a.id} className="soc-panel p-5 border-l-4 border-l-red-500 space-y-4">
                  <div className="flex flex-col lg:flex-row justify-between gap-4">
                    <div className="space-y-1.5 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs text-cyan-400 font-bold">{a.alert_code}</span>
                        <span
                          className={`px-2 py-0.5 text-[10px] font-bold rounded ${
                            a.severity === "CRITICAL"
                              ? "bg-red-500/20 text-red-400"
                              : a.severity === "HIGH"
                              ? "bg-orange-500/20 text-orange-400"
                              : "bg-yellow-500/20 text-yellow-300"
                          }`}
                        >
                          {a.severity} • {a.alert_type}
                        </span>
                        <span className="px-2 py-0.5 text-[10px] font-mono rounded bg-slate-800 text-slate-200">
                          STATUS: {a.status}
                        </span>
                        {a.occurrence_count > 1 && (
                          <span className="text-[10px] text-slate-400">
                            (Deduplicated ×{a.occurrence_count}, Escalation L{a.escalation_level})
                          </span>
                        )}
                      </div>
                      <h3 className="text-base font-semibold text-white">{a.title}</h3>
                      <p className="text-xs text-slate-300">{a.description}</p>
                      <p className="text-xs text-cyan-300">
                        <strong>Recommended Action:</strong> {a.recommended_action}
                      </p>
                      <div className="text-[11px] text-slate-400 flex flex-wrap gap-4 pt-1">
                        <span>Location: {a.location_name}</span>
                        <span>Zone: {a.zone_name}</span>
                        <span>Camera: {a.camera_code}</span>
                        <span>People: {a.people_detected}</span>
                        <span>Time: {new Date(a.detected_at).toLocaleString()}</span>
                        {a.assigned_team_name && <span className="text-emerald-400">Team: {a.assigned_team_name}</span>}
                      </div>
                    </div>

                    {(a.snapshot_path || a.camera_id) && (
                      <div className="w-full lg:w-60 shrink-0">
                        <img
                          src={a.snapshot_path || (a.camera_id ? getCameraFrameUrl(a.camera_id) : "")}
                          onError={(e) => {
                            (e.target as HTMLImageElement).style.display = "none";
                          }}
                          alt="Incident feed"
                          className="w-full h-36 object-cover rounded-lg border border-slate-800 bg-black"
                        />
                      </div>
                    )}
                  </div>

                  {/* Operator Action Controls */}
                  <div className="pt-3 border-t border-slate-800 flex flex-wrap items-center gap-2">
                    <button
                      onClick={() => handleAction(a.id, "ACKNOWLEDGED")}
                      className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-blue-500/20 hover:bg-blue-500/30 text-blue-300 border border-blue-500/40"
                    >
                      ACKNOWLEDGE
                    </button>

                    <div className="flex items-center gap-1.5">
                      <select
                        className="bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-slate-200"
                        value={selectedTeamMap[a.id] ?? a.assigned_team_id ?? ""}
                        onChange={(e) => setSelectedTeamMap({ ...selectedTeamMap, [a.id]: Number(e.target.value) })}
                      >
                        <option value="">Select Response Team...</option>
                        {teams.map((t) => (
                          <option key={t.id} value={t.id}>
                            {t.name} ({t.status})
                          </option>
                        ))}
                      </select>
                      <button
                        onClick={() => handleAction(a.id, "INVESTIGATING", selectedTeamMap[a.id])}
                        className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-cyan-500/20 hover:bg-cyan-500/30 text-cyan-300 border border-cyan-500/40"
                      >
                        ASSIGN TEAM
                      </button>
                    </div>

                    <button
                      onClick={() => handleAction(a.id, "INVESTIGATING")}
                      className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-amber-500/20 hover:bg-amber-500/30 text-amber-300 border border-amber-500/40"
                    >
                      MARK INVESTIGATING
                    </button>
                    <button
                      onClick={() => handleAction(a.id, "FALSE_ALARM")}
                      className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700"
                    >
                      FALSE ALARM
                    </button>
                    <button
                      onClick={() => handleAction(a.id, "RESOLVED")}
                      className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-300 border border-emerald-500/40 ml-auto"
                    >
                      <Check className="w-3.5 h-3.5 inline mr-1" />
                      RESOLVE INCIDENT
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </>
      )}

      {activeTab === "recipients" && (
        <div className="space-y-4">
          {canManageConfig && (
            <form onSubmit={handleAddRecipient} className="soc-panel p-5 grid grid-cols-1 md:grid-cols-3 gap-4">
              <div className="md:col-span-3 text-sm font-semibold text-white">Add Alert Recipient</div>
              <input
                className="soc-input"
                required
                placeholder="Recipient Name"
                value={recForm.name}
                onChange={(e) => setRecForm({ ...recForm, name: e.target.value })}
              />
              <input
                className="soc-input"
                type="email"
                placeholder="Email Address"
                value={recForm.email}
                onChange={(e) => setRecForm({ ...recForm, email: e.target.value })}
              />
              <input
                className="soc-input"
                placeholder="Phone (+1...)"
                value={recForm.phone}
                onChange={(e) => setRecForm({ ...recForm, phone: e.target.value })}
              />
              <select
                className="soc-input"
                value={recForm.location_id}
                onChange={(e) => setRecForm({ ...recForm, location_id: e.target.value })}
              >
                <option value="">All Locations</option>
                {locations.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.name}
                  </option>
                ))}
              </select>
              <select
                className="soc-input"
                value={recForm.min_severity}
                onChange={(e) => setRecForm({ ...recForm, min_severity: e.target.value })}
              >
                <option value="INFO">Min Severity: INFO</option>
                <option value="WARNING">Min Severity: WARNING</option>
                <option value="HIGH">Min Severity: HIGH</option>
                <option value="CRITICAL">Min Severity: CRITICAL</option>
              </select>
              <div className="flex items-center gap-4 text-xs text-slate-300">
                <label className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={recForm.notify_email}
                    onChange={(e) => setRecForm({ ...recForm, notify_email: e.target.checked })}
                  />
                  Email
                </label>
                <label className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={recForm.notify_sms}
                    onChange={(e) => setRecForm({ ...recForm, notify_sms: e.target.checked })}
                  />
                  SMS
                </label>
                <button type="submit" className="soc-btn-primary text-xs ml-auto">
                  <Plus className="w-3.5 h-3.5" /> Add
                </button>
              </div>
            </form>
          )}

          <div className="soc-panel p-5 overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-2">Name</th>
                  <th className="py-2">Role</th>
                  <th className="py-2">Email</th>
                  <th className="py-2">Phone</th>
                  <th className="py-2">Min Severity</th>
                  <th className="py-2">Channels</th>
                  <th className="py-2"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {recipients.map((r) => (
                  <tr key={r.id}>
                    <td className="py-2.5 text-white font-medium">{r.name}</td>
                    <td className="py-2.5 text-slate-400">{r.role_label}</td>
                    <td className="py-2.5 text-cyan-300">{r.email || "—"}</td>
                    <td className="py-2.5">{r.phone || "—"}</td>
                    <td className="py-2.5 font-mono">{r.min_severity}</td>
                    <td className="py-2.5">
                      {r.notify_email && <span className="mr-2 text-emerald-400">Email</span>}
                      {r.notify_sms && <span className="text-blue-400">SMS</span>}
                    </td>
                    <td className="py-2.5 text-right">
                      {canManageConfig && (
                        <button
                          onClick={async () => {
                            await apiFetch(`/api/recipients/${r.id}`, { method: "DELETE" });
                            await loadAll();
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
      )}

      {activeTab === "teams" && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {teams.map((t) => (
            <div key={t.id} className="soc-panel p-5 space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-mono text-xs text-cyan-400">{t.team_code}</span>
                <span className="px-2 py-0.5 text-[10px] font-bold rounded bg-slate-800 text-emerald-400">
                  {t.status}
                </span>
              </div>
              <div className="text-base font-semibold text-white">{t.name}</div>
              <div className="text-xs text-slate-400">{t.specialty}</div>
              <div className="text-xs text-slate-300 pt-1">
                Phone: {t.contact_phone} • Email: {t.contact_email}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
