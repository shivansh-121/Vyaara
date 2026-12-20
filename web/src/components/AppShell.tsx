import React from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  Anchor,
  Building2,
  Calculator,
  ClipboardCheck,
  FileCheck2,
  FileSpreadsheet,
  Inbox,
  LayoutDashboard,
  LogOut,
  ReceiptIndianRupee,
  Settings,
  ShieldCheck,
  Ship,
  Truck,
  Users,
} from "lucide-react";
import { apiClient } from "../api/client";
import type { CompanySettings } from "../api/types";
import { useAuth } from "../auth/AuthContext";

interface NavItem {
  to: string;
  label: string;
  perm?: string;
  icon: React.ComponentType<{ className?: string }>;
}

const NAV_ITEMS: NavItem[] = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/enquiries", label: "Enquiries", perm: "enquiries:read", icon: Inbox },
  { to: "/rates", label: "Rate Management", perm: "rates:read", icon: Calculator },
  { to: "/quotations", label: "Quotations", perm: "quotations:read", icon: FileSpreadsheet },
  { to: "/shipments", label: "Shipments", perm: "shipments:read", icon: Ship },
  { to: "/documents", label: "Documents", perm: "documents:read", icon: FileCheck2 },
  { to: "/customs", label: "Customs", perm: "customs:read", icon: ClipboardCheck },
  { to: "/finance", label: "Finance", perm: "finance:read", icon: ReceiptIndianRupee },
  { to: "/customers", label: "Customers", perm: "customers:read", icon: Building2 },
  { to: "/vendors", label: "Vendors", perm: "vendors:read", icon: Truck },
  { to: "/reports", label: "Reports", perm: "reports:read", icon: Activity },
  { to: "/users", label: "Users & Permissions", perm: "users:read", icon: Users },
  { to: "/settings", label: "System Settings", perm: "settings:read", icon: Settings },
  { to: "/audit-logs", label: "Audit Logs", perm: "audit:read", icon: ShieldCheck },
];

export const AppShell: React.FC = () => {
  const { user, logout, hasPermission } = useAuth();
  const navigate = useNavigate();

  const { data: company } = useQuery({
    queryKey: ["company-settings"],
    queryFn: async () => (await apiClient.get<CompanySettings>("/settings/company")).data,
    enabled: hasPermission("settings:read"),
  });

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      <aside className="w-60 shrink-0 border-r border-slate-200 bg-white flex flex-col">
        <div className="px-4 py-4 border-b border-slate-200 flex items-center gap-2.5">
          <div className="h-8 w-8 rounded bg-slate-900 text-white flex items-center justify-center">
            <Anchor className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <div className="text-sm font-semibold text-slate-900 truncate">
              {company?.trade_name || company?.legal_name || "Vyaara Freight ERP"}
            </div>
            <div className="text-[11px] text-slate-500 truncate">India → UAE Sea Export</div>
          </div>
        </div>

        <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-0.5">
          {NAV_ITEMS.filter((item) => !item.perm || hasPermission(item.perm)).map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 rounded px-2.5 py-2 text-xs font-medium transition-colors ${
                    isActive
                      ? "bg-slate-900 text-white"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-slate-200 p-3">
          <div className="text-xs font-medium text-slate-900 truncate">{user?.full_name}</div>
          <div className="text-[11px] text-slate-500 truncate">{user?.roles.join(", ")}</div>
          <button
            onClick={handleLogout}
            className="mt-2.5 w-full erp-btn-secondary justify-center text-slate-700"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign Out
          </button>
        </div>
      </aside>

      <div className="flex-1 min-w-0 flex flex-col">
        {company && !company.is_configured && (
          <div className="bg-amber-50 border-b border-amber-200 px-6 py-2 text-xs text-amber-900 flex items-center justify-between">
            <span>
              <strong>Configuration Required:</strong> Legal entity, GSTIN, IEC, and bank details are not yet configured. No commercial defaults are loaded.
            </span>
            {hasPermission("settings:write") && (
              <NavLink to="/settings" className="font-semibold underline">
                Configure System Settings
              </NavLink>
            )}
          </div>
        )}
        <main className="flex-1 p-6 max-w-7xl w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
