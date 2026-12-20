import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient, exportRowsToCsv, extractApiError } from "../api/client";
import { ErrorBanner, PageHeader, StatusBadge } from "../components/ui";
import { useAuth } from "../auth/AuthContext";

export const ReportsPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [triageText, setTriageText] = useState("");

  const { data: lanes = [] } = useQuery({
    queryKey: ["lane-summary"],
    queryFn: async () => (await apiClient.get("/reports/lane-summary")).data,
  });
  const { data: aging = [] } = useQuery({
    queryKey: ["customer-aging"],
    queryFn: async () => (await apiClient.get("/reports/customer-aging")).data,
  });
  const { data: aiQueue = [] } = useQuery({
    queryKey: ["ai-extractions"],
    queryFn: async () => (await apiClient.get("/ai/extractions")).data,
    enabled: hasPermission("ai:read"),
  });

  const runTriage = useMutation({
    mutationFn: async () => apiClient.post("/ai/triage-enquiry", { raw_text: triageText }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["ai-extractions"] });
      setTriageText("");
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const reviewAi = useMutation({
    mutationFn: async ({ id, decision }: { id: string; decision: string }) =>
      apiClient.post(`/ai/extractions/${id}/review`, { decision }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["ai-extractions"] }),
    onError: (e) => setError(extractApiError(e)),
  });

  return (
    <div>
      <PageHeader
        title="Reports, Analytics & AI Review Queue"
        subtitle="Persisted lane metrics, receivables aging, and human-reviewed AI triage"
        actions={
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() =>
                exportRowsToCsv(
                  "trade_lanes.csv",
                  ["POL", "POD", "Shipments", "Total Gross Weight (KG)"],
                  lanes.map((l: any) => [l.pol_code, l.pod_code, l.shipment_count, l.total_gross_weight_kg])
                )
              }
              className="erp-btn-secondary"
            >
              Export Lanes CSV
            </button>
            <button
              type="button"
              onClick={() =>
                exportRowsToCsv(
                  "receivables_aging.csv",
                  ["Customer", "Open Invoices", "Outstanding (INR)"],
                  aging.map((a: any) => [a.customer_name, a.open_invoices, a.outstanding_inr])
                )
              }
              className="erp-btn-secondary"
            >
              Export Aging CSV
            </button>
          </div>
        }
      />
      <ErrorBanner message={error} />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
        <div className="erp-card p-4">
          <h2 className="text-sm font-semibold mb-3">Trade Lane Volume</h2>
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="text-slate-500 border-b border-slate-200">
                <th className="py-2">POL → POD</th>
                <th className="py-2">Shipments</th>
                <th className="py-2">Total Weight (KG)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 font-mono">
              {lanes.map((l: any, idx: number) => (
                <tr key={idx}>
                  <td className="py-2">{l.pol_code} → {l.pod_code}</td>
                  <td className="py-2">{l.shipment_count}</td>
                  <td className="py-2">{l.total_gross_weight_kg}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="erp-card p-4">
          <h2 className="text-sm font-semibold mb-3">Customer Receivables Aging (INR)</h2>
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="text-slate-500 border-b border-slate-200">
                <th className="py-2">Customer</th>
                <th className="py-2">Open Invoices</th>
                <th className="py-2">Outstanding (INR)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {aging.map((a: any) => (
                <tr key={a.customer_id}>
                  <td className="py-2">{a.customer_name}</td>
                  <td className="py-2 font-mono">{a.open_invoices}</td>
                  <td className="py-2 font-mono font-semibold">{a.outstanding_inr}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {hasPermission("ai:run") && (
        <div className="erp-card p-4">
          <h2 className="text-sm font-semibold mb-2">AI Enquiry Email Triage (Human Review Required)</h2>
          <textarea
            className="erp-input h-20 mb-2"
            placeholder="Paste customer enquiry email text to extract HS code, weights, Incoterms, and missing fields..."
            value={triageText}
            onChange={(e) => setTriageText(e.target.value)}
          />
          <button onClick={() => runTriage.mutate()} disabled={triageText.length < 5} className="erp-btn-primary mb-4">
            Analyze Text
          </button>

          <div className="space-y-2">
            {aiQueue.map((item: any) => (
              <div key={item.id} className="border border-slate-200 rounded p-3 text-xs">
                <div className="flex justify-between items-center">
                  <span className="font-semibold">{item.task_type} ({item.model_name})</span>
                  <StatusBadge value={item.review_status} />
                </div>
                <div className="mt-1 font-mono text-[11px]">
                  Extracted: {JSON.stringify(item.extracted_fields)} | Missing: {item.missing_fields.join(", ") || "None"}
                </div>
                {item.review_status === "REVIEW_REQUIRED" && hasPermission("ai:review") && (
                  <div className="mt-2 flex gap-2">
                    <button onClick={() => reviewAi.mutate({ id: item.id, decision: "APPROVED_BY_HUMAN" })} className="erp-btn-primary py-1 px-2">
                      Approve Extraction
                    </button>
                    <button onClick={() => reviewAi.mutate({ id: item.id, decision: "REJECTED" })} className="erp-btn-secondary py-1 px-2">
                      Reject
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
