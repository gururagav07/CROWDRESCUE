import React, { useEffect, useState } from "react";
import { CheckCircle2, Mail, MessageSquare, Save, Shield, Users } from "lucide-react";
import { apiFetch } from "../services/api";
import { User } from "../types";
import { useAuth } from "../context/AuthContext";

export const SettingsPage: React.FC = () => {
  const { hasRole } = useAuth();
  const isSuperAdmin = hasRole("SUPER_ADMIN");

  const [channels, setChannels] = useState<any>(null);
  const [settingsList, setSettingsList] = useState<any[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [message, setMessage] = useState("");

  const [smtpForm, setSmtpForm] = useState({
    smtp_host: "",
    smtp_port: 587,
    smtp_username: "",
    smtp_password: "",
    smtp_from_email: "alerts@crowdrescue.local",
    smtp_use_tls: true,
  });

  const [smsForm, setSmsForm] = useState({
    twilio_account_sid: "",
    twilio_auth_token: "",
    twilio_from_number: "",
  });

  const [testEmailTo, setTestEmailTo] = useState("");
  const [testSmsTo, setTestSmsTo] = useState("");

  const [newUser, setNewUser] = useState({
    username: "",
    email: "",
    full_name: "",
    password: "",
    role_name: "OPERATOR",
  });

  const loadAll = async () => {
    const [ch, sets, usrs, logs] = await Promise.all([
      apiFetch("/api/settings/channels"),
      apiFetch<any[]>("/api/settings"),
      apiFetch<User[]>("/api/auth/users"),
      apiFetch<any[]>("/api/auth/audit-logs?limit=40"),
    ]);
    setChannels(ch);
    setSettingsList(sets);
    setUsers(usrs);
    setAuditLogs(logs);

    const smtpRow = sets.find((s) => s.key === "smtp_config");
    if (smtpRow?.value_json) setSmtpForm((f) => ({ ...f, ...smtpRow.value_json }));
    const smsRow = sets.find((s) => s.key === "sms_config");
    if (smsRow?.value_json) setSmsForm((f) => ({ ...f, ...smsRow.value_json }));
  };

  useEffect(() => {
    loadAll();
  }, []);

  const saveSetting = async (key: string, value_json: any) => {
    await apiFetch(`/api/settings/${key}`, {
      method: "PUT",
      body: JSON.stringify({ value_json }),
    });
    setMessage(`Saved configuration '${key}'.`);
    await loadAll();
  };

  const handleTestEmail = async () => {
    if (!testEmailTo) return;
    const res = await apiFetch<any>("/api/settings/test-email", {
      method: "POST",
      body: JSON.stringify({ to_email: testEmailTo }),
    });
    setMessage(`SMTP Test Result: ${res.delivery_status} ${res.provider_response || res.error || ""}`);
  };

  const handleTestSms = async () => {
    if (!testSmsTo) return;
    const res = await apiFetch<any>("/api/settings/test-sms", {
      method: "POST",
      body: JSON.stringify({ to_phone: testSmsTo }),
    });
    setMessage(`SMS Test Result: ${res.delivery_status} ${res.provider_response || res.error || ""}`);
  };

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/api/auth/users", {
      method: "POST",
      body: JSON.stringify(newUser),
    });
    setNewUser({ username: "", email: "", full_name: "", password: "", role_name: "OPERATOR" });
    setMessage("New user created.");
    await loadAll();
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">System Configuration &amp; Access Control</h1>
        <p className="text-xs text-slate-400">
          Configure AI thresholds, notification SMTP/SMS providers, cooldowns, and user roles. Secrets are never exposed to the browser.
        </p>
      </div>

      {message && (
        <div className="p-3 rounded-lg bg-cyan-500/15 border border-cyan-500/40 text-cyan-200 text-xs flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          {message}
        </div>
      )}

      {/* Channel Configuration Status */}
      {channels && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          {Object.entries(channels).map(([k, v]: [string, any]) => (
            <div key={k} className="soc-panel p-3.5 text-xs">
              <div className="text-slate-400 uppercase text-[10px]">{k.replace("_", " ")}</div>
              <div
                className={`text-sm font-bold mt-1 ${
                  v.configured ? "text-emerald-400" : "text-amber-400"
                }`}
              >
                {v.status}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* AI & Threshold Settings */}
      <div className="soc-panel p-5 space-y-4">
        <h2 className="text-sm font-semibold text-white">AI Detection, Density Thresholds &amp; Cooldowns</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {settingsList
            .filter((s) => !s.is_secret && s.value_json && "value" in s.value_json)
            .map((s) => (
              <div key={s.key} className="p-3 rounded-lg bg-slate-900 border border-slate-800 space-y-2">
                <div className="text-xs font-mono text-cyan-300">{s.key}</div>
                <div className="text-[11px] text-slate-400">{s.description}</div>
                <div className="flex gap-2">
                  <input
                    className="soc-input text-xs"
                    defaultValue={String(s.value_json.value)}
                    id={`setting-${s.key}`}
                  />
                  <button
                    onClick={() => {
                      const el = document.getElementById(`setting-${s.key}`) as HTMLInputElement;
                      const raw = el.value;
                      const parsed = raw === "true" ? true : raw === "false" ? false : Number(raw);
                      saveSetting(s.key, { value: Number.isNaN(parsed) ? raw : parsed });
                    }}
                    className="soc-btn-secondary text-xs px-3"
                  >
                    <Save className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            ))}
        </div>
      </div>

      {/* SMTP & SMS Providers */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="soc-panel p-5 space-y-3">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <Mail className="w-4 h-4 text-cyan-400" /> Email SMTP Configuration
          </h3>
          <div className="grid grid-cols-2 gap-3">
            <input
              className="soc-input"
              placeholder="SMTP Host (e.g. smtp.gmail.com)"
              value={smtpForm.smtp_host}
              onChange={(e) => setSmtpForm({ ...smtpForm, smtp_host: e.target.value })}
            />
            <input
              type="number"
              className="soc-input"
              placeholder="Port (587)"
              value={smtpForm.smtp_port}
              onChange={(e) => setSmtpForm({ ...smtpForm, smtp_port: Number(e.target.value) })}
            />
            <input
              className="soc-input"
              placeholder="SMTP Username"
              value={smtpForm.smtp_username}
              onChange={(e) => setSmtpForm({ ...smtpForm, smtp_username: e.target.value })}
            />
            <input
              type="password"
              className="soc-input"
              placeholder="SMTP Password / App Key"
              value={smtpForm.smtp_password}
              onChange={(e) => setSmtpForm({ ...smtpForm, smtp_password: e.target.value })}
            />
            <input
              className="soc-input col-span-2"
              placeholder="From Email"
              value={smtpForm.smtp_from_email}
              onChange={(e) => setSmtpForm({ ...smtpForm, smtp_from_email: e.target.value })}
            />
          </div>
          <div className="flex flex-wrap gap-2 pt-2">
            <button onClick={() => saveSetting("smtp_config", smtpForm)} className="soc-btn-primary text-xs">
              Save SMTP Settings
            </button>
            <input
              className="soc-input w-48 text-xs"
              placeholder="Test recipient email"
              value={testEmailTo}
              onChange={(e) => setTestEmailTo(e.target.value)}
            />
            <button onClick={handleTestEmail} className="soc-btn-secondary text-xs">
              Send Test Email
            </button>
          </div>
        </div>

        <div className="soc-panel p-5 space-y-3">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <MessageSquare className="w-4 h-4 text-blue-400" /> SMS Provider (Twilio)
          </h3>
          <div className="space-y-3">
            <input
              className="soc-input"
              placeholder="Twilio Account SID"
              value={smsForm.twilio_account_sid}
              onChange={(e) => setSmsForm({ ...smsForm, twilio_account_sid: e.target.value })}
            />
            <input
              type="password"
              className="soc-input"
              placeholder="Twilio Auth Token"
              value={smsForm.twilio_auth_token}
              onChange={(e) => setSmsForm({ ...smsForm, twilio_auth_token: e.target.value })}
            />
            <input
              className="soc-input"
              placeholder="From Number (+1...)"
              value={smsForm.twilio_from_number}
              onChange={(e) => setSmsForm({ ...smsForm, twilio_from_number: e.target.value })}
            />
          </div>
          <div className="flex flex-wrap gap-2 pt-2">
            <button onClick={() => saveSetting("sms_config", smsForm)} className="soc-btn-primary text-xs">
              Save SMS Settings
            </button>
            <input
              className="soc-input w-44 text-xs"
              placeholder="Test phone (+1...)"
              value={testSmsTo}
              onChange={(e) => setTestSmsTo(e.target.value)}
            />
            <button onClick={handleTestSms} className="soc-btn-secondary text-xs">
              Test SMS
            </button>
          </div>
        </div>
      </div>

      {/* RBAC Users Management */}
      {isSuperAdmin && (
        <div className="soc-panel p-5 space-y-4">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <Users className="w-4 h-4 text-cyan-400" /> User Accounts &amp; RBAC Roles
          </h3>
          <form onSubmit={handleCreateUser} className="grid grid-cols-1 md:grid-cols-6 gap-2">
            <input
              className="soc-input"
              required
              placeholder="Username"
              value={newUser.username}
              onChange={(e) => setNewUser({ ...newUser, username: e.target.value })}
            />
            <input
              className="soc-input"
              required
              type="email"
              placeholder="Email"
              value={newUser.email}
              onChange={(e) => setNewUser({ ...newUser, email: e.target.value })}
            />
            <input
              className="soc-input"
              required
              placeholder="Full Name"
              value={newUser.full_name}
              onChange={(e) => setNewUser({ ...newUser, full_name: e.target.value })}
            />
            <input
              className="soc-input"
              required
              type="password"
              placeholder="Password (8+ chars)"
              value={newUser.password}
              onChange={(e) => setNewUser({ ...newUser, password: e.target.value })}
            />
            <select
              className="soc-input"
              value={newUser.role_name}
              onChange={(e) => setNewUser({ ...newUser, role_name: e.target.value })}
            >
              <option value="SUPER_ADMIN">SUPER_ADMIN</option>
              <option value="ADMINISTRATOR">ADMINISTRATOR</option>
              <option value="OPERATOR">OPERATOR</option>
              <option value="RESPONDER">RESPONDER</option>
            </select>
            <button type="submit" className="soc-btn-primary text-xs">
              Create User
            </button>
          </form>

          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-2">Username</th>
                  <th className="py-2">Full Name</th>
                  <th className="py-2">Email</th>
                  <th className="py-2">Role</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {users.map((u) => (
                  <tr key={u.id}>
                    <td className="py-2 font-mono text-cyan-300">{u.username}</td>
                    <td className="py-2 text-white">{u.full_name}</td>
                    <td className="py-2 text-slate-300">{u.email}</td>
                    <td className="py-2 font-mono">{u.role.name}</td>
                    <td className="py-2">{u.is_active ? "Active" : "Disabled"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Audit Logs */}
      <div className="soc-panel p-5">
        <h3 className="text-sm font-semibold text-white mb-3 flex items-center gap-2">
          <Shield className="w-4 h-4 text-blue-400" /> Security &amp; Operational Audit Logs
        </h3>
        <div className="max-h-56 overflow-y-auto text-xs space-y-1.5">
          {auditLogs.map((l) => (
            <div key={l.id} className="flex justify-between p-2 rounded bg-slate-900/70 border border-slate-800/70">
              <span>
                <strong className="text-cyan-400">{l.username}</strong> — {l.action} ({l.resource_type} #{l.resource_id})
              </span>
              <span className="text-slate-500">{new Date(l.created_at).toLocaleString()}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
