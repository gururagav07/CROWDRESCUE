import React, { useState } from "react";
import { Activity, AlertCircle, Lock, ShieldCheck, User as UserIcon } from "lucide-react";
import { useAuth } from "../context/AuthContext";

export const LoginPage: React.FC = () => {
  const { login } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await login(username, password);
    } catch (err: any) {
      setError(err.message || "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#050914] flex items-center justify-center p-4 relative overflow-hidden">
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_25%_20%,rgba(6,182,212,0.14),transparent_40%),radial-gradient(circle_at_80%_75%,rgba(59,130,246,0.14),transparent_40%)]" />

      <div className="soc-panel w-full max-w-md p-8 relative z-10 border-slate-800">
        <div className="flex items-center gap-3 mb-6">
          <div className="w-11 h-11 rounded-xl bg-gradient-to-br from-cyan-400 to-blue-600 flex items-center justify-center shadow-lg shadow-cyan-500/25">
            <Activity className="w-6 h-6 text-slate-950 stroke-[2.5]" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-white tracking-tight">
              Crowd<span className="text-cyan-400">Rescue</span>
            </h1>
            <p className="text-xs text-slate-400 uppercase tracking-wider">
              Intelligent Emergency Monitoring
            </p>
          </div>
        </div>

        <h2 className="text-lg font-semibold text-slate-100 mb-1">Authorized Operator Sign-In</h2>
        <p className="text-xs text-slate-400 mb-6">
          Role-based access control for Super Admins, Administrators, Operators, and Field Responders.
        </p>

        {error && (
          <div className="mb-4 p-3 rounded-lg bg-red-500/15 border border-red-500/40 text-red-300 text-xs flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1.5">Username</label>
            <div className="relative">
              <UserIcon className="w-4 h-4 text-slate-500 absolute left-3 top-2.5" />
              <input
                type="text"
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="superadmin"
                className="soc-input pl-9"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1.5">Password</label>
            <div className="relative">
              <Lock className="w-4 h-4 text-slate-500 absolute left-3 top-2.5" />
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••••••"
                className="soc-input pl-9"
              />
            </div>
          </div>

          <button type="submit" disabled={submitting} className="soc-btn-primary w-full py-2.5">
            <ShieldCheck className="w-4 h-4" />
            {submitting ? "Authenticating..." : "Access Control Center"}
          </button>
        </form>

        <div className="mt-6 pt-5 border-t border-slate-800/80 text-[11px] text-slate-400 space-y-1.5">
          <div className="font-semibold text-slate-300">Default Seeded Roles (Change in Production):</div>
          <div className="flex justify-between font-mono">
            <span>superadmin</span>
            <span className="text-cyan-400">CrowdRescue@2026!</span>
          </div>
          <div className="flex justify-between font-mono">
            <span>operator1</span>
            <span className="text-slate-300">Operator@2026!</span>
          </div>
          <div className="flex justify-between font-mono">
            <span>responder1</span>
            <span className="text-slate-300">Responder@2026!</span>
          </div>
        </div>
      </div>
    </div>
  );
};
