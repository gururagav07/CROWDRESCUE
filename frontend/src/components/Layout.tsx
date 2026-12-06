import React, { useState } from "react";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bell,
  Camera,
  Flame,
  LayoutDashboard,
  LogOut,
  MapPin,
  Menu,
  Radio,
  Settings,
  ShieldAlert,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";

export type NavTab =
  | "dashboard"
  | "cameras"
  | "heatmap"
  | "emergencies"
  | "zones"
  | "analytics"
  | "settings";

interface LayoutProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  wsConnected: boolean;
  activeEmergencies: number;
  browserPushGranted: boolean;
  onRequestBrowserPush: () => void;
  children: React.ReactNode;
}

export const Layout: React.FC<LayoutProps> = ({
  activeTab,
  onSelectTab,
  wsConnected,
  activeEmergencies,
  browserPushGranted,
  onRequestBrowserPush,
  children,
}) => {
  const { user, logout, hasRole } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  const navItems: { id: NavTab; label: string; icon: React.ReactNode; badge?: number; adminOnly?: boolean }[] = [
    { id: "dashboard", label: "Operations Center", icon: <LayoutDashboard className="w-4 h-4" /> },
    { id: "cameras", label: "Live AI Cameras", icon: <Camera className="w-4 h-4" /> },
    { id: "heatmap", label: "Heatmap & Risk AI", icon: <Flame className="w-4 h-4" /> },
    {
      id: "emergencies",
      label: "Emergency Center",
      icon: <ShieldAlert className="w-4 h-4" />,
      badge: activeEmergencies > 0 ? activeEmergencies : undefined,
    },
    { id: "zones", label: "Zones & Locations", icon: <MapPin className="w-4 h-4" /> },
    { id: "analytics", label: "Analytics & Reports", icon: <BarChart3 className="w-4 h-4" /> },
    {
      id: "settings",
      label: "System Settings",
      icon: <Settings className="w-4 h-4" />,
      adminOnly: !hasRole("SUPER_ADMIN", "ADMINISTRATOR"),
    },
  ];

  const SidebarContent = (
    <div className="flex flex-col h-full bg-[#060b16] border-r border-slate-800/80 w-64">
      <div className="px-5 py-5 border-b border-slate-800/80 flex items-center gap-3">
        <div className="w-9 h-9 rounded-lg bg-gradient-to-br from-cyan-400 to-blue-600 flex items-center justify-center shadow-lg shadow-cyan-500/20">
          <Activity className="w-5 h-5 text-slate-950 stroke-[2.5]" />
        </div>
        <div>
          <div className="text-base font-bold tracking-wide text-white">
            Crowd<span className="text-cyan-400">Rescue</span>
          </div>
          <div className="text-[10px] uppercase tracking-widest text-slate-400">
            Emergency AI Ops
          </div>
        </div>
      </div>

      <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
        {navItems
          .filter((item) => !item.adminOnly)
          .map((item) => {
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => {
                  onSelectTab(item.id);
                  setMobileOpen(false);
                }}
                className={`w-full flex items-center justify-between px-3.5 py-2.5 rounded-lg text-sm font-medium transition ${
                  active
                    ? "bg-cyan-500/15 text-cyan-300 border border-cyan-500/30 shadow-sm"
                    : "text-slate-400 hover:text-slate-100 hover:bg-slate-800/60"
                }`}
              >
                <span className="flex items-center gap-3">
                  {item.icon}
                  {item.label}
                </span>
                {item.badge !== undefined && (
                  <span className="px-2 py-0.5 text-xs font-bold rounded-full bg-red-500 text-white animate-pulse">
                    {item.badge}
                  </span>
                )}
              </button>
            );
          })}
      </nav>

      <div className="p-4 border-t border-slate-800/80 space-y-3">
        <div className="bg-slate-900/80 border border-slate-800 rounded-lg p-3 space-y-2">
          <div className="flex items-center justify-between text-xs">
            <span className="text-slate-400 flex items-center gap-1.5">
              <Radio className={`w-3.5 h-3.5 ${wsConnected ? "text-emerald-400" : "text-red-400"}`} />
              Live Telemetry
            </span>
            <span className={`font-semibold ${wsConnected ? "text-emerald-400" : "text-amber-400"}`}>
              {wsConnected ? "STREAMING" : "POLLING"}
            </span>
          </div>
          <button
            onClick={onRequestBrowserPush}
            className="w-full flex items-center justify-between text-xs px-2.5 py-1.5 rounded bg-slate-800/90 hover:bg-slate-800 text-slate-300 transition"
          >
            <span className="flex items-center gap-1.5">
              <Bell className="w-3.5 h-3.5 text-cyan-400" />
              Browser Alerts
            </span>
            <span className={browserPushGranted ? "text-emerald-400 font-semibold" : "text-amber-400"}>
              {browserPushGranted ? "ENABLED" : "ENABLE"}
            </span>
          </button>
        </div>

        <div className="flex items-center justify-between pt-1">
          <div className="min-w-0">
            <p className="text-sm font-semibold text-white truncate">{user?.full_name}</p>
            <p className="text-[11px] text-cyan-400 font-mono">{user?.role.name}</p>
          </div>
          <button
            onClick={logout}
            title="Sign Out"
            className="p-2 rounded-lg text-slate-400 hover:text-red-400 hover:bg-red-500/10 transition"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[#050914] text-slate-100">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block shrink-0">{SidebarContent}</aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-black/70" onClick={() => setMobileOpen(false)} />
          <div className="relative z-10">{SidebarContent}</div>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 border-b border-slate-800/80 bg-[#070d1c]/90 backdrop-blur px-4 lg:px-6 flex items-center justify-between sticky top-0 z-30">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(!mobileOpen)}
              className="lg:hidden p-2 rounded-lg text-slate-300 hover:bg-slate-800"
            >
              {mobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
            </button>
            <span className="text-xs uppercase tracking-widest text-slate-400 font-semibold">
              Public Safety &amp; Crowd Intelligence Platform
            </span>
          </div>
          <div className="flex items-center gap-3">
            {activeEmergencies > 0 && (
              <button
                onClick={() => onSelectTab("emergencies")}
                className="flex items-center gap-2 px-3 py-1 rounded-full bg-red-500/15 border border-red-500/40 text-red-400 text-xs font-semibold hover:bg-red-500/25 transition"
              >
                <AlertTriangle className="w-3.5 h-3.5 animate-pulse" />
                {activeEmergencies} Active Emergency{activeEmergencies > 1 ? "s" : ""}
              </button>
            )}
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6 overflow-y-auto">{children}</main>
      </div>
    </div>
  );
};
