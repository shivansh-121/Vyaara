import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { apiClient, downloadAuthenticatedFile, exportRowsToCsv, extractApiError } from "../api/client";
import type { Customer, Enquiry, Port } from "../api/types";
import { ErrorBanner, FilterToolbar, PageHeader, StatusBadge } from "../components/ui";
import { useAuth } from "../auth/AuthContext";

export const EnquiriesPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [aiResult, setAiResult] = useState<any | null>(null);
  const [uploadTypes, setUploadTypes] = useState<Record<string, string>>({});
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  const { data: enquiries = [] } = useQuery({
    queryKey: ["enquiries"],
    queryFn: async () => (await apiClient.get<Enquiry[]>("/enquiries")).data,
  });
  const { data: customers = [] } = useQuery({
    queryKey: ["customers"],
    queryFn: async () => (await apiClient.get<Customer[]>("/customers")).data,
    enabled: hasPermission("customers:read"),
  });
  const { data: ports = [] } = useQuery({
    queryKey: ["ports"],
    queryFn: async () => (await apiClient.get<Port[]>("/master/ports")).data,
  });

  const { register, handleSubmit, reset } = useForm({
    defaultValues: {
      customer_id: "",
      shipper_name: "",
      consignee_name: "",
      origin_city: "Surat",
      origin_port_id: "",
      destination_city: "Dubai",
      destination_port_id: "",
      shipment_type: "FCL",
      cargo_description: "",
      hs_code: "",
      package_count: 10,
      gross_weight_kg: "12000.00",
      net_weight_kg: "11500.00",
      container_type: "20GP",
      container_count: 1,
      incoterm: "CFR",
    },
  });

  const createEnquiry = useMutation({
    mutationFn: async (d: any) =>
      apiClient.post("/enquiries", {
        ...d,
        origin_port_id: d.origin_port_id || null,
        destination_port_id: d.destination_port_id || null,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["enquiries"] });
      reset();
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const checkMissing = useMutation({
    mutationFn: async (id: string) => (await apiClient.post(`/ai/check-enquiry/${id}`)).data,
    onSuccess: (res) => setAiResult(res),
    onError: (e) => setError(extractApiError(e)),
  });

  const extractAttachmentAi = useMutation({
    mutationFn: async ({ enquiryId, attId }: { enquiryId: string; attId: string }) =>
      (await apiClient.post(`/ai/triage-attachment/${enquiryId}/${attId}`)).data,
    onSuccess: (res) => setAiResult(res),
    onError: (e) => setError(extractApiError(e)),
  });

  const uploadAttachment = useMutation({
    mutationFn: async ({ enquiryId, attachmentType, file }: { enquiryId: string; attachmentType: string; file: File }) => {
      const formData = new FormData();
      formData.append("attachment_type", attachmentType);
      formData.append("file", file);
      return apiClient.post(`/enquiries/${enquiryId}/attachments`, formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["enquiries"] });
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  return (
    <div>
      <PageHeader title="Freight Enquiries" subtitle="Capture India → UAE export cargo specifications, Incoterms, and supporting documents" />
      <ErrorBanner message={error} />

      {aiResult && (
        <div className="mb-4 erp-card p-3.5 bg-slate-50 text-xs">
          <div className="font-semibold">Compliance & Missing-Field Check ({aiResult.model_name})</div>
          <div>Missing Fields: {aiResult.missing_fields?.join(", ") || "None"}</div>
          <div>Warnings: {aiResult.warnings?.join(" | ") || "None"}</div>
        </div>
      )}

      {hasPermission("enquiries:write") && (
        <form onSubmit={handleSubmit((d) => createEnquiry.mutate(d))} className="erp-card p-4 mb-6">
          <h2 className="text-xs font-semibold uppercase text-slate-600 mb-3">New Export Enquiry</h2>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <div>
              <label className="erp-label">Customer *</label>
              <select className="erp-input" required {...register("customer_id")}>
                <option value="">Select Customer</option>
                {customers.map((c) => (
                  <option key={c.id} value={c.id}>{c.customer_code} - {c.legal_name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="erp-label">Shipper Name *</label>
              <input className="erp-input" required {...register("shipper_name")} />
            </div>
            <div>
              <label className="erp-label">Consignee Name *</label>
              <input className="erp-input" required {...register("consignee_name")} />
            </div>
            <div>
              <label className="erp-label">Incoterm *</label>
              <select className="erp-input" {...register("incoterm")}>
                {["EXW", "FCA", "FOB", "CFR", "CIF", "DAP", "DDP"].map((i) => (
                  <option key={i} value={i}>{i}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="erp-label">Origin Port (POL)</label>
              <select className="erp-input" {...register("origin_port_id")}>
                <option value="">Select POL</option>
                {ports.map((p) => (
                  <option key={p.id} value={p.id}>{p.name} ({p.unlocode})</option>
                ))}
              </select>
            </div>
            <div>
              <label className="erp-label">Destination Port (POD)</label>
              <select className="erp-input" {...register("destination_port_id")}>
                <option value="">Select POD</option>
                {ports.map((p) => (
                  <option key={p.id} value={p.id}>{p.name} ({p.unlocode})</option>
                ))}
              </select>
            </div>
            <div>
              <label className="erp-label">Container Type</label>
              <select className="erp-input" {...register("container_type")}>
                <option value="20GP">20GP</option>
                <option value="40GP">40GP</option>
                <option value="40HC">40HC</option>
                <option value="20RF">20RF</option>
              </select>
            </div>
            <div>
              <label className="erp-label">Container Count</label>
              <input type="number" className="erp-input" min={1} {...register("container_count")} />
            </div>
            <div className="md:col-span-2">
              <label className="erp-label">Cargo Description *</label>
              <input className="erp-input" required placeholder="Synthetic woven textiles..." {...register("cargo_description")} />
            </div>
            <div>
              <label className="erp-label">Gross Weight (KG) *</label>
              <input className="erp-input" required {...register("gross_weight_kg")} />
            </div>
            <div>
              <label className="erp-label">Net Weight (KG) *</label>
              <input className="erp-input" required {...register("net_weight_kg")} />
            </div>
          </div>
          <div className="mt-3 flex justify-end">
            <button type="submit" className="erp-btn-primary">Create Enquiry</button>
          </div>
        </form>
      )}

      <div className="erp-card overflow-x-auto">
        <FilterToolbar
          search={search}
          onSearchChange={setSearch}
          placeholder="Search enquiry #, shipper, consignee, cargo..."
          statusFilter={statusFilter}
          onStatusFilterChange={setStatusFilter}
          statuses={["SUBMITTED", "QUOTED", "BOOKED", "CANCELLED"]}
          onExportCsv={() =>
            exportRowsToCsv(
              "enquiries.csv",
              ["Enquiry #", "Shipper", "Consignee", "Origin", "Destination", "Type", "Incoterm", "Gross KG", "Status"],
              enquiries.map((e) => [
                e.enquiry_number,
                e.shipper_name,
                e.consignee_name,
                e.origin_city,
                e.destination_city,
                e.shipment_type,
                e.incoterm,
                e.gross_weight_kg,
                e.status,
              ])
            )
          }
        />
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase">
            <tr>
              <th className="px-4 py-2.5">Enquiry #</th>
              <th className="px-4 py-2.5">Lane</th>
              <th className="px-4 py-2.5">Cargo</th>
              <th className="px-4 py-2.5">Equipment / Weight</th>
              <th className="px-4 py-2.5">Incoterm</th>
              <th className="px-4 py-2.5">Status</th>
              <th className="px-4 py-2.5">Attachments</th>
              <th className="px-4 py-2.5">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {enquiries
              .filter((e) => {
                const q = search.toLowerCase();
                const matchQ =
                  !q ||
                  e.enquiry_number.toLowerCase().includes(q) ||
                  e.shipper_name.toLowerCase().includes(q) ||
                  e.consignee_name.toLowerCase().includes(q) ||
                  e.cargo_description.toLowerCase().includes(q);
                const matchSt = !statusFilter || e.status === statusFilter;
                return matchQ && matchSt;
              })
              .map((e) => (
              <tr key={e.id}>
                <td className="px-4 py-3 font-mono font-medium">{e.enquiry_number}</td>
                <td className="px-4 py-3">{e.origin_city} → {e.destination_city}</td>
                <td className="px-4 py-3">{e.cargo_description}</td>
                <td className="px-4 py-3 font-mono">{e.container_count}×{e.container_type} ({e.gross_weight_kg} KG)</td>
                <td className="px-4 py-3 font-mono">{e.incoterm}</td>
                <td className="px-4 py-3"><StatusBadge value={e.status} /></td>
                <td className="px-4 py-3 space-y-1.5">
                  {e.attachments.length === 0 ? (
                    <span className="text-slate-400">None</span>
                  ) : (
                    e.attachments.map((att) => (
                      <div key={att.id} className="flex flex-wrap items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() =>
                            downloadAuthenticatedFile(
                              `/enquiries/${e.id}/attachments/${att.id}/download`,
                              att.file_name
                            ).catch((err) => setError(extractApiError(err)))
                          }
                          className="text-[11px] text-slate-800 underline hover:text-slate-950"
                        >
                          {att.attachment_type}: {att.file_name}
                        </button>
                        {hasPermission("ai:run") && (
                          <button
                            type="button"
                            onClick={() => extractAttachmentAi.mutate({ enquiryId: e.id, attId: att.id })}
                            className="text-[10px] text-slate-600 underline"
                          >
                            AI Extract
                          </button>
                        )}
                      </div>
                    ))
                  )}
                  {hasPermission("enquiries:write") && (
                    <div className="flex items-center gap-1 pt-1">
                      <select
                        className="erp-input py-0.5 px-1 text-[11px]"
                        value={uploadTypes[e.id] || "COMMERCIAL_INVOICE"}
                        onChange={(ev) => setUploadTypes((prev) => ({ ...prev, [e.id]: ev.target.value }))}
                      >
                        <option value="COMMERCIAL_INVOICE">Commercial Invoice</option>
                        <option value="PACKING_LIST">Packing List</option>
                        <option value="MSDS">MSDS</option>
                        <option value="OTHER">Other</option>
                      </select>
                      <label className="erp-btn-secondary py-0.5 px-2 text-[11px] cursor-pointer shrink-0">
                        Upload
                        <input
                          type="file"
                          className="hidden"
                          onChange={(ev) => {
                            const f = ev.target.files?.[0];
                            if (f) {
                              uploadAttachment.mutate({
                                enquiryId: e.id,
                                attachmentType: uploadTypes[e.id] || "COMMERCIAL_INVOICE",
                                file: f,
                              });
                              ev.target.value = "";
                            }
                          }}
                        />
                      </label>
                    </div>
                  )}
                </td>
                <td className="px-4 py-3 flex flex-wrap gap-1.5">
                  {hasPermission("quotations:write") && (
                    <button
                      type="button"
                      onClick={() => {
                        const params = new URLSearchParams({ enquiryId: e.id });
                        if (e.origin_port_id) params.set("polId", e.origin_port_id);
                        if (e.destination_port_id) params.set("podId", e.destination_port_id);
                        navigate(`/quotations?${params.toString()}`);
                      }}
                      className="erp-btn-primary py-1 px-2"
                    >
                      Create Quote
                    </button>
                  )}
                  {hasPermission("ai:run") && (
                    <button onClick={() => checkMissing.mutate(e.id)} className="erp-btn-secondary py-1 px-2">
                      Check Missing Info
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
