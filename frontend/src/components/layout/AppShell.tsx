import React, { useState } from "react";
import {
  Activity,
  AlertOctagon,
  ArrowLeftRight,
  BarChart3,
  Bell,
  Bot,
  Briefcase,
  Building2,
  Calculator,
  CalendarClock,
  CheckSquare,
  CreditCard,
  DollarSign,
  FileSpreadsheet,
  FileText,
  GitBranch,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  PieChart,
  Plug,
  Receipt,
  Search,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Sliders,
  Sparkles,
  Sun,
  TrendingUp,
  Users,
  Wallet,
  X,
} from "lucide-react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { useTheme } from "../../context/ThemeContext";
import { Badge } from "../ui/Primitives";

interface NavItem {
  label: string;
  to: string;
  icon: React.ComponentType<{ className?: string }>;
  iconColor: string;
  permission?: string;
}

interface NavSection {
  title: string;
  items: NavItem[];
}

export const NAV_SECTIONS: NavSection[] = [
  {
    title: "Overview",
    items: [
      { label: "Dashboard", to: "/", icon: LayoutDashboard, iconColor: "bg-sky-100 text-sky-600 dark:bg-sky-950/70 dark:text-sky-400" },
      { label: "Financial Health", to: "/health", icon: Activity, iconColor: "bg-emerald-100 text-emerald-600 dark:bg-emerald-950/70 dark:text-emerald-400" },
      { label: "Activity Center", to: "/activity", icon: Bell, iconColor: "bg-amber-100 text-amber-600 dark:bg-amber-950/70 dark:text-amber-400" },
    ],
  },
  {
    title: "AI Intelligence",
    items: [
      { label: "AI Finance Copilot", to: "/copilot", icon: Sparkles, iconColor: "bg-violet-100 text-violet-600 dark:bg-violet-950/70 dark:text-violet-400" },
      { label: "AI Agents", to: "/agents", icon: Bot, iconColor: "bg-indigo-100 text-indigo-600 dark:bg-indigo-950/70 dark:text-indigo-400" },
      { label: "Investigations", to: "/investigations", icon: Search, iconColor: "bg-cyan-100 text-cyan-600 dark:bg-cyan-950/70 dark:text-cyan-400" },
      { label: "Knowledge Base", to: "/knowledge", icon: FileText, iconColor: "bg-teal-100 text-teal-600 dark:bg-teal-950/70 dark:text-teal-400" },
    ],
  },
  {
    title: "Financial Operations",
    items: [
      { label: "Documents", to: "/documents", icon: FileSpreadsheet, iconColor: "bg-blue-100 text-blue-600 dark:bg-blue-950/70 dark:text-blue-400" },
      { label: "Transactions", to: "/transactions", icon: ArrowLeftRight, iconColor: "bg-purple-100 text-purple-600 dark:bg-purple-950/70 dark:text-purple-400" },
      { label: "Bank Reconciliation", to: "/reconciliation", icon: CheckSquare, iconColor: "bg-emerald-100 text-emerald-600 dark:bg-emerald-950/70 dark:text-emerald-400" },
      { label: "Accounts Payable", to: "/payables", icon: CreditCard, iconColor: "bg-rose-100 text-rose-600 dark:bg-rose-950/70 dark:text-rose-400" },
      { label: "Accounts Receivable", to: "/receivables", icon: DollarSign, iconColor: "bg-green-100 text-green-600 dark:bg-green-950/70 dark:text-green-400" },
      { label: "Expenses", to: "/expenses", icon: Receipt, iconColor: "bg-orange-100 text-orange-600 dark:bg-orange-950/70 dark:text-orange-400" },
      { label: "Vendors", to: "/vendors", icon: Building2, iconColor: "bg-cyan-100 text-cyan-600 dark:bg-cyan-950/70 dark:text-cyan-400" },
      { label: "Customers", to: "/customers", icon: Users, iconColor: "bg-pink-100 text-pink-600 dark:bg-pink-950/70 dark:text-pink-400" },
      { label: "Procurement", to: "/procurement", icon: Briefcase, iconColor: "bg-amber-100 text-amber-600 dark:bg-amber-950/70 dark:text-amber-400" },
    ],
  },
  {
    title: "Financial Intelligence",
    items: [
      { label: "Cash Flow", to: "/cash-flow", icon: Wallet, iconColor: "bg-teal-100 text-teal-600 dark:bg-teal-950/70 dark:text-teal-400" },
      { label: "Forecasting", to: "/forecasting", icon: TrendingUp, iconColor: "bg-indigo-100 text-indigo-600 dark:bg-indigo-950/70 dark:text-indigo-400" },
      { label: "Budgeting", to: "/budgeting", icon: PieChart, iconColor: "bg-fuchsia-100 text-fuchsia-600 dark:bg-fuchsia-950/70 dark:text-fuchsia-400" },
      { label: "Profitability", to: "/profitability", icon: BarChart3, iconColor: "bg-emerald-100 text-emerald-600 dark:bg-emerald-950/70 dark:text-emerald-400" },
      { label: "Financial Statements", to: "/reports", icon: FileText, iconColor: "bg-sky-100 text-sky-600 dark:bg-sky-950/70 dark:text-sky-400" },
      { label: "Scenario Simulator", to: "/simulator", icon: Sliders, iconColor: "bg-violet-100 text-violet-600 dark:bg-violet-950/70 dark:text-violet-400" },
    ],
  },
  {
    title: "Risk & Compliance",
    items: [
      { label: "Risk & Alerts", to: "/risk", icon: ShieldAlert, iconColor: "bg-red-100 text-red-600 dark:bg-red-950/70 dark:text-red-400" },
      { label: "Fraud Investigations", to: "/fraud", icon: AlertOctagon, iconColor: "bg-rose-100 text-rose-600 dark:bg-rose-950/70 dark:text-rose-400" },
      { label: "Tax Intelligence", to: "/tax", icon: Calculator, iconColor: "bg-amber-100 text-amber-600 dark:bg-amber-950/70 dark:text-amber-400" },
      { label: "Audit & Compliance", to: "/audit", icon: ShieldCheck, iconColor: "bg-teal-100 text-teal-600 dark:bg-teal-950/70 dark:text-teal-400", permission: "audit:read" },
      { label: "Month-End Closing", to: "/month-end", icon: CalendarClock, iconColor: "bg-indigo-100 text-indigo-600 dark:bg-indigo-950/70 dark:text-indigo-400" },
    ],
  },
  {
    title: "Automation",
    items: [
      { label: "Workflow Builder", to: "/workflows", icon: GitBranch, iconColor: "bg-cyan-100 text-cyan-600 dark:bg-cyan-950/70 dark:text-cyan-400" },
      { label: "Approvals", to: "/approvals", icon: CheckSquare, iconColor: "bg-emerald-100 text-emerald-600 dark:bg-emerald-950/70 dark:text-emerald-400" },
      { label: "Scheduled Tasks", to: "/scheduled", icon: CalendarClock, iconColor: "bg-orange-100 text-orange-600 dark:bg-orange-950/70 dark:text-orange-400" },
      { label: "Notifications", to: "/activity", icon: MessageSquare, iconColor: "bg-pink-100 text-pink-600 dark:bg-pink-950/70 dark:text-pink-400" },
    ],
  },
  {
    title: "Administration",
    items: [
      { label: "Integrations", to: "/integrations", icon: Plug, iconColor: "bg-blue-100 text-blue-600 dark:bg-blue-950/70 dark:text-blue-400" },
      { label: "Team & Permissions", to: "/team", icon: Users, iconColor: "bg-violet-100 text-violet-600 dark:bg-violet-950/70 dark:text-violet-400", permission: "admin:users" },
      { label: "Organization Settings", to: "/settings", icon: Settings, iconColor: "bg-sky-100 text-sky-600 dark:bg-sky-950/70 dark:text-sky-400" },
      { label: "AI Usage & Costs", to: "/ai-usage", icon: Bot, iconColor: "bg-fuchsia-100 text-fuchsia-600 dark:bg-fuchsia-950/70 dark:text-fuchsia-400" },
      { label: "Audit Logs", to: "/audit-logs", icon: ShieldCheck, iconColor: "bg-emerald-100 text-emerald-600 dark:bg-emerald-950/70 dark:text-emerald-400", permission: "audit:read" },
    ],
  },
];

export function AppShell() {
  const { user, organization, hasPermission, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [sidebarVisible, setSidebarVisible] = useState<boolean>(() => {
    const saved = localStorage.getItem("finpilot_sidebar_visible");
    return saved !== "false";
  });
  const navigate = useNavigate();

  const toggleDesktopSidebar = () => {
    setSidebarVisible((prev) => {
      const next = !prev;
      localStorage.setItem("finpilot_sidebar_visible", String(next));
      return next;
    });
  };

  const renderNav = (collapsed = false) => (
    <nav aria-label="Main navigation" className={collapsed ? "space-y-2 px-2 py-3" : "space-y-5 px-3 py-4"}>
      {NAV_SECTIONS.map((section) => {
        const visibleItems = section.items.filter(
          (item) => !item.permission || hasPermission(item.permission),
        );
        if (visibleItems.length === 0) return null;
        return (
          <div key={section.title}>
            {!collapsed && (
              <div className="px-3 text-[11px] font-semibold uppercase tracking-wider text-ink/50 dark:text-slate-500">
                {section.title}
              </div>
            )}
            <div className={collapsed ? "space-y-1 border-b border-divider pb-2 dark:border-slate-800" : "mt-1.5 space-y-0.5"}>
              {visibleItems.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={`${section.title}-${item.label}`}
                    to={item.to}
                    end={item.to === "/"}
                    title={collapsed ? item.label : undefined}
                    aria-label={item.label}
                    onClick={() => setMobileOpen(false)}
                    className={({ isActive }) =>
                      `group flex items-center ${
                        collapsed ? "justify-center px-2 py-2" : "gap-2.5 px-3 py-2"
                      } rounded-lg text-sm font-medium transition ${
                        isActive
                          ? "bg-white text-cold-dark shadow-sm ring-1 ring-simplicity dark:bg-indigo-950/60 dark:text-indigo-300 dark:ring-indigo-900"
                          : "text-cold-dark/80 hover:bg-white/60 hover:text-cold-dark dark:text-slate-300 dark:hover:bg-slate-800/70 dark:hover:text-white"
                      }`
                    }
                  >
                    {({ isActive }) => (
                      <>
                        <span
                          className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-md transition group-hover:scale-105 ${
                            item.iconColor
                          } ${isActive ? "shadow-sm ring-1 ring-inset ring-black/10 dark:ring-white/15" : ""}`}
                        >
                          <Icon className="h-3.5 w-3.5" />
                        </span>
                        {!collapsed && <span className="truncate">{item.label}</span>}
                      </>
                    )}
                  </NavLink>
                );
              })}
            </div>
          </div>
        );
      })}
    </nav>
  );

  return (
    <div className="flex min-h-screen bg-canvas text-ink dark:bg-slate-950 dark:text-slate-100">
      {/* Stable Fixed-Height Desktop Sidebar (expands to w-64, collapses to w-16 keeping Logo visible) */}
      <aside
        aria-label="Desktop sidebar"
        className={`hidden shrink-0 border-r border-divider bg-mist transition-all duration-200 dark:border-slate-800 dark:bg-slate-900 lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col ${
          sidebarVisible ? "w-64" : "w-16"
        }`}
      >
        <div
          className={`flex h-16 shrink-0 items-center border-b border-simplicity bg-white/60 dark:border-slate-800 dark:bg-slate-900 ${
            sidebarVisible ? "gap-2.5 px-4" : "justify-center px-2"
          }`}
        >
          <div className="flex min-w-0 items-center gap-2.5">
            <div
              data-testid="sidebar-logo"
              title="FinPilot AI"
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-600 via-teal-500 to-emerald-500 text-white shadow-sm ring-1 ring-white/25"
            >
              <Sparkles className="h-4 w-4" />
            </div>
            {sidebarVisible && (
              <div className="min-w-0">
                <div className="truncate text-sm font-bold tracking-tight text-cold-dark dark:text-white">
                  FinPilot AI
                </div>
                <div className="truncate text-[11px] text-smoke dark:text-slate-400">
                  Financial Intelligence
                </div>
              </div>
            )}
          </div>
        </div>
        <div className="flex-1 overflow-y-auto overscroll-contain">
          {renderNav(!sidebarVisible)}
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-950/50"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative z-10 flex w-72 flex-col border-r border-divider bg-mist dark:border-slate-800 dark:bg-slate-900">
            <div className="flex h-16 items-center justify-between border-b border-divider px-5 dark:border-slate-800">
              <div className="flex items-center gap-2.5">
                <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-600 via-teal-500 to-emerald-500 text-white shadow-sm">
                  <Sparkles className="h-3.5 w-3.5" />
                </div>
                <span className="text-sm font-bold text-ink dark:text-white">FinPilot AI</span>
              </div>
              <button
                type="button"
                aria-label="Close navigation"
                onClick={() => setMobileOpen(false)}
                className="rounded-lg p-1.5 text-muted-icon hover:bg-canvas hover:text-ink dark:hover:bg-slate-800"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto">{renderNav()}</div>
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col bg-coconut dark:bg-slate-950">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-simplicity bg-white/95 px-4 backdrop-blur dark:border-slate-800 dark:bg-slate-900/95 sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              aria-label="Open navigation"
              onClick={() => setMobileOpen(true)}
              className="rounded-lg p-2 text-muted-icon hover:bg-mist hover:text-ink dark:text-slate-300 dark:hover:bg-slate-800 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <button
              type="button"
              aria-label={sidebarVisible ? "Hide sidebar" : "Show sidebar"}
              title={sidebarVisible ? "Hide sidebar" : "Show sidebar"}
              onClick={toggleDesktopSidebar}
              className="hidden items-center justify-center rounded-lg border border-divider bg-mist/60 p-2 text-brand transition hover:bg-mist dark:border-slate-700 dark:bg-slate-800 dark:text-indigo-400 lg:inline-flex"
            >
              {sidebarVisible ? (
                <PanelLeftClose className="h-4 w-4" />
              ) : (
                <PanelLeftOpen className="h-4 w-4" />
              )}
            </button>
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold text-ink dark:text-white">
                {organization?.name ?? "FinPilot Workspace"}
              </span>
              {organization?.default_currency && (
                <Badge variant="neutral">{organization.default_currency}</Badge>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2 sm:gap-3">
            <button
              type="button"
              onClick={() => navigate("/copilot")}
              className="hidden items-center gap-1.5 rounded-lg bg-brand px-3 py-1.5 text-xs font-medium text-white hover:bg-brand-hover sm:inline-flex"
            >
              <Sparkles className="h-3.5 w-3.5" /> Ask Gemini
            </button>

            <button
              type="button"
              aria-label="Toggle color theme"
              onClick={toggleTheme}
              className="rounded-lg border border-divider bg-mist/60 p-2 text-ink/75 hover:bg-mist dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>

            <div className="hidden items-center gap-2 border-l border-divider pl-3 dark:border-slate-800 sm:flex">
              <div className="text-right">
                <div className="text-xs font-semibold text-ink dark:text-white">
                  {user?.full_name}
                </div>
                <div className="text-[11px] uppercase text-ink/60 dark:text-slate-400">
                  {user?.role}
                </div>
              </div>
            </div>

            <button
              type="button"
              aria-label="Sign out"
              onClick={logout}
              className="rounded-lg border border-divider p-2 text-muted-icon hover:bg-rose-50 hover:text-rose-600 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-rose-950/40"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 bg-coconut p-4 dark:bg-slate-950 sm:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
