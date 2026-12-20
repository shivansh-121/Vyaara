import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient, extractApiError } from "../api/client";
import { ErrorBanner, PageHeader, StatusBadge } from "../components/ui";
import { useAuth } from "../auth/AuthContext";

export const DashboardPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);

  const { data: stats } = useQuery({
    queryKey: ["dashboard"],
    queryFn: async () => (await apiClient.get("/reports/dashboard")).data,
  });

  const { data: approvals = [] } = useQuery({
    queryKey: ["approvals", "PENDING"],
    queryFn: async () => (await apiClient.get("/approvals?status=PENDING")).data,
    enabled: hasPermission("quotations:read"),
  });

  const { data: notifications = [] } = useQuery({
    queryKey: ["notifications"],
    queryFn: async () => (await apiClient.get("/notifications")).data,
  });

  const decideMutation = useMutation({
    mutationFn: async ({ id, decision }: { id: string; decision: "APPROVED" | "REJECTED" }) =>
      apiClient.post(`/approvals/${id}/decide`, { decision }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["approvals"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const markReadMutation = useMutation({
    mutationFn: async (id: string) => apiClient.post(`/notifications/${id}/read`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }),
    onError: (e) => setError(extractApiError(e)),
  });

  return (
    <div>
      <PageHeader
        title="Operations & Financial Control Tower"
        subtitle="Real-time persisted metrics across enquiries, pricing, customs, shipments, and receivables"
      />
      <ErrorBanner message={error} />

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <div className="erp-card p-4">
          <div className="text-xs text-slate-500">Total Enquiries</div>
          <div className="mt-1 text-2xl font-semibold font-mono">{stats?.total_enquiries ?? stats?.enquiries ?? 0}</div>
        </div>
        <div className="erp-card p-4">
          <div className="text-xs text-slate-500">Open Quotations</div>
          <div className="mt-1 text-2xl font-semibold font-mono">{stats?.open_quotations ?? stats?.pending_quotes ?? 0}</div>
        </div>
        <div className="erp-card p-4">
          <div className="text-xs text-slate-500">Active Shipments</div>
          <div className="mt-1 text-2xl font-semibold font-mono">{stats?.active_shipments ?? 0}</div>
        </div>
        <div className="erp-card p-4">
          <div className="text-xs text-slate-500">Outstanding Receivables (INR)</div>
          <div className="mt-1 text-2xl font-semibold font-mono">
            {stats?.outstanding_receivables_inr ?? stats?.outstanding_balance ?? "0.00"}
          </div>
        </div>
      </div>

      {stats?.net_revenue_inr !== undefined && (
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-6">
          <div className="erp-card p-4">
            <div className="text-xs text-slate-500">Net Revenue (INR)</div>
            <div className="mt-1 text-lg font-semibold font-mono">{stats.net_revenue_inr}</div>
          </div>
          <div className="erp-card p-4">
            <div className="text-xs text-slate-500">Allocated Direct Costs (INR)</div>
            <div className="mt-1 text-lg font-semibold font-mono">{stats.total_cost_inr}</div>
          </div>
          <div className="erp-card p-4">
            <div className="text-xs text-slate-500">Gross Profit (INR)</div>
            <div className="mt-1 text-lg font-semibold font-mono text-emerald-700">{stats.gross_profit_inr}</div>
          </div>
          <div className="erp-card p-4">
            <div className="text-xs text-slate-500">Pending Customs Clearances</div>
            <div className="mt-1 text-lg font-semibold font-mono">{stats.pending_customs}</div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="erp-card p-4">
          <h2 className="text-sm font-semibold text-slate-900 mb-3">Pending Internal Approval Requests</h2>
          {approvals.length === 0 ? (
            <p className="text-xs text-slate-500">No pending approval requests.</p>
          ) : (
            <div className="space-y-2.5">
              {approvals.map((a: any) => (
                <div key={a.id} className="border border-slate-200 rounded p-3 flex items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <StatusBadge value={a.request_type} />
                      <span className="text-[11px] text-slate-500">Requires {a.required_role}</span>
                    </div>
                    <p className="mt-1 text-xs text-slate-800">{a.summary}</p>
                  </div>
                  {hasPermission("quotations:approve") && (
                    <div className="flex gap-1.5 shrink-0">
                      <button
                        onClick={() => decideMutation.mutate({ id: a.id, decision: "APPROVED" })}
                        className="erp-btn-primary py-1 px-2.5"
                      >
                        Approve
                      </button>
                      <button
                        onClick={() => decideMutation.mutate({ id: a.id, decision: "REJECTED" })}
                        className="erp-btn-secondary py-1 px-2.5"
                      >
                        Reject
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="erp-card p-4">
          <h2 className="text-sm font-semibold text-slate-900 mb-3">System & Compliance Notifications</h2>
          {notifications.length === 0 ? (
            <p className="text-xs text-slate-500">No active notifications.</p>
          ) : (
            <div className="space-y-2">
              {notifications.map((n: any) => (
                <div
                  key={n.id}
                  onClick={() => {
                    if (!n.is_read) {
                      markReadMutation.mutate(n.id);
                    }
                  }}
                  className={`border rounded p-2.5 text-xs transition ${
                    n.is_read
                      ? "border-slate-200 bg-white text-slate-600"
                      : "border-slate-400 bg-slate-50 cursor-pointer hover:bg-slate-100"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="font-medium text-slate-900">{n.title}</div>
                    {!n.is_read ? (
                      <button
                        type="button"
                        onClick={(ev) => {
                          ev.stopPropagation();
                          markReadMutation.mutate(n.id);
                        }}
                        className="text-[11px] font-medium text-slate-700 underline shrink-0"
                      >
                        Mark read
                      </button>
                    ) : (
                      <span className="text-[10px] text-slate-400 shrink-0">Read</span>
                    )}
                  </div>
                  <div className="text-slate-600 mt-0.5">{n.body}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
