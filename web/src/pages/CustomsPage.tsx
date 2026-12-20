import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient, extractApiError } from "../api/client";
import type { Shipment, Vendor } from "../api/types";
import { ErrorBanner, PageHeader, StatusBadge } from "../components/ui";
import { useAuth } from "../auth/AuthContext";

const CLEARANCE_STATUSES = [
  "NOT_STARTED",
  "DOCS_PENDING",
  "READY_FOR_FILING",
  "FILED_AUTHORIZED_CHANNEL",
  "EXAMINATION",
  "CLEARED",
  "HOLD",
];

type CustomsFormDraft = {
  customs_broker_vendor_id: string;
  ad_code: string;
  shipping_bill_number: string;
  esanchit_irn: string;
  leo_number: string;
  leo_date: string;
  clearance_status: string;
};

export const CustomsPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [drafts, setDrafts] = useState<Record<string, Partial<CustomsFormDraft>>>({});

  const { data: records = [] } = useQuery({
    queryKey: ["customs"],
    queryFn: async () => (await apiClient.get("/customs")).data,
  });

  const { data: shipments = [] } = useQuery({
    queryKey: ["shipments"],
    queryFn: async () => (await apiClient.get<Shipment[]>("/shipments")).data,
    enabled: hasPermission("shipments:read"),
  });

  const { data: chaVendors = [] } = useQuery({
    queryKey: ["vendors", "CHA"],
    queryFn: async () => (await apiClient.get<Vendor[]>("/master/vendors?vendor_type=CHA")).data,
    enabled: hasPermission("vendors:read"),
  });

  const shipmentMap = new Map(shipments.map((s) => [s.id, s]));
  const chaMap = new Map(chaVendors.map((v) => [v.id, v]));

  const getField = (rec: any, key: keyof CustomsFormDraft): string => {
    const edited = drafts[rec.shipment_id]?.[key];
    if (edited !== undefined) return edited;
    return rec[key] ? String(rec[key]) : "";
  };

  const setField = (shipmentId: string, key: keyof CustomsFormDraft, val: string) => {
    setDrafts((prev) => ({
      ...prev,
      [shipmentId]: { ...(prev[shipmentId] || {}), [key]: val },
    }));
  };

  const updateRecord = useMutation({
    mutationFn: async ({ shipmentId, body }: { shipmentId: string; body: any }) =>
      apiClient.patch(`/customs/shipments/${shipmentId}`, body),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["customs"] });
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const toggleCheck = useMutation({
    mutationFn: async ({ shipmentId, code, status }: { shipmentId: string; code: string; status: string }) =>
      apiClient.post(`/customs/shipments/${shipmentId}/checklist/${code}`, { status }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["customs"] });
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const authorizeFiling = useMutation({
    mutationFn: async (shipmentId: string) =>
      apiClient.post(`/customs/shipments/${shipmentId}/authorize-filing`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["customs"] });
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  return (
    <div>
      <PageHeader
        title="Indian Export Customs & Compliance"
        subtitle="IEC verification, HS/restricted screening, CHA assignment, e-SANCHIT IRN, Shipping Bill / LEO tracking, and ICEGATE handoff control"
      />
      <ErrorBanner message={error} />

      <div className="space-y-4">
        {records.map((rec: any) => {
          const ship = shipmentMap.get(rec.shipment_id);
          const cha = rec.customs_broker_vendor_id ? chaMap.get(rec.customs_broker_vendor_id) : null;
          return (
            <div key={rec.id} className="erp-card p-4">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-200">
                <div>
                  <div className="text-sm font-semibold font-mono">
                    {ship ? `${ship.shipment_reference} — ${ship.origin_city} → ${ship.destination_city}` : `Shipment ID: ${rec.shipment_id}`}
                  </div>
                  <div className="text-xs text-slate-500">
                    Channel: <span className="font-mono">{rec.external_channel_status}</span> | CHA:{" "}
                    <span className="font-medium">{cha ? cha.legal_name : "Unassigned"}</span> | IEC:{" "}
                    <span className="font-mono">{rec.iec_number || "Not set"}</span> | SB:{" "}
                    <span className="font-mono">{rec.shipping_bill_number || "Pending"}</span> | LEO:{" "}
                    <span className="font-mono">{rec.leo_number || "Pending"}</span>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge value={rec.clearance_status} />
                  {hasPermission("customs:submit") && (
                    <button onClick={() => authorizeFiling.mutate(rec.shipment_id)} className="erp-btn-primary py-1">
                      Authorize Filing
                    </button>
                  )}
                </div>
              </div>

              {hasPermission("customs:write") && (
                <div className="grid grid-cols-1 md:grid-cols-4 gap-2.5 my-3">
                  <div>
                    <label className="erp-label">CHA / Customs Broker</label>
                    <select
                      className="erp-input"
                      value={getField(rec, "customs_broker_vendor_id")}
                      onChange={(e) => setField(rec.shipment_id, "customs_broker_vendor_id", e.target.value)}
                    >
                      <option value="">Assign CHA</option>
                      {chaVendors.map((v) => (
                        <option key={v.id} value={v.id}>{v.vendor_code} - {v.legal_name}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="erp-label">AD Code</label>
                    <input
                      className="erp-input"
                      placeholder="Bank AD Code"
                      value={getField(rec, "ad_code")}
                      onChange={(e) => setField(rec.shipment_id, "ad_code", e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="erp-label">Shipping Bill #</label>
                    <input
                      className="erp-input"
                      placeholder="Shipping Bill #"
                      value={getField(rec, "shipping_bill_number")}
                      onChange={(e) => setField(rec.shipment_id, "shipping_bill_number", e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="erp-label">e-SANCHIT IRN</label>
                    <input
                      className="erp-input"
                      placeholder="e-SANCHIT IRN"
                      value={getField(rec, "esanchit_irn")}
                      onChange={(e) => setField(rec.shipment_id, "esanchit_irn", e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="erp-label">LEO Number</label>
                    <input
                      className="erp-input"
                      placeholder="Let Export Order #"
                      value={getField(rec, "leo_number")}
                      onChange={(e) => setField(rec.shipment_id, "leo_number", e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="erp-label">LEO Date</label>
                    <input
                      className="erp-input"
                      type="date"
                      value={getField(rec, "leo_date")}
                      onChange={(e) => setField(rec.shipment_id, "leo_date", e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="erp-label">Clearance Status</label>
                    <select
                      className="erp-input"
                      value={getField(rec, "clearance_status") || rec.clearance_status}
                      onChange={(e) => setField(rec.shipment_id, "clearance_status", e.target.value)}
                    >
                      {CLEARANCE_STATUSES.map((st) => (
                        <option key={st} value={st}>{st}</option>
                      ))}
                    </select>
                  </div>
                  <div className="flex items-end">
                    <button
                      onClick={() =>
                        updateRecord.mutate({
                          shipmentId: rec.shipment_id,
                          body: {
                            customs_broker_vendor_id: getField(rec, "customs_broker_vendor_id") || null,
                            ad_code: getField(rec, "ad_code") || null,
                            shipping_bill_number: getField(rec, "shipping_bill_number") || null,
                            esanchit_irn: getField(rec, "esanchit_irn") || null,
                            leo_number: getField(rec, "leo_number") || null,
                            leo_date: getField(rec, "leo_date") || null,
                            clearance_status: getField(rec, "clearance_status") || rec.clearance_status,
                            iec_verified: true,
                            restricted_goods_checked: true,
                            restricted_goods_status: "CLEAR",
                          },
                        })
                      }
                      className="erp-btn-secondary w-full"
                    >
                      Save Customs & IEC Checks
                    </button>
                  </div>
                </div>
              )}

              <div className="grid grid-cols-1 md:grid-cols-3 gap-2 mt-3">
                {rec.checklists.map((c: any) => (
                  <div key={c.id} className="border border-slate-200 rounded p-2.5 text-xs flex items-center justify-between gap-2">
                    <div>
                      <div className="font-medium">{c.item_label}</div>
                      <div className="mt-1"><StatusBadge value={c.status} /></div>
                    </div>
                    {hasPermission("customs:write") && (
                      <div className="flex flex-wrap gap-1 shrink-0">
                        {c.status !== "PASSED" && (
                          <button
                            onClick={() => toggleCheck.mutate({ shipmentId: rec.shipment_id, code: c.item_code, status: "PASSED" })}
                            className="erp-btn-secondary py-1 px-2"
                          >
                            Pass
                          </button>
                        )}
                        {c.status !== "FAILED" && (
                          <button
                            onClick={() => toggleCheck.mutate({ shipmentId: rec.shipment_id, code: c.item_code, status: "FAILED" })}
                            className="erp-btn-danger py-1 px-2"
                          >
                            Fail
                          </button>
                        )}
                        {!c.is_mandatory && c.status !== "WAIVED" && (
                          <button
                            onClick={() => toggleCheck.mutate({ shipmentId: rec.shipment_id, code: c.item_code, status: "WAIVED" })}
                            className="erp-btn-secondary py-1 px-2"
                          >
                            Waive
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
