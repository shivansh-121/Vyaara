import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { apiClient, downloadAuthenticatedFile, extractApiError } from "../api/client";
import type { Customer } from "../api/types";
import { ErrorBanner, PageHeader, StatusBadge } from "../components/ui";
import { useAuth } from "../auth/AuthContext";

const customerSchema = z.object({
  customer_code: z.string().min(2),
  legal_name: z.string().min(2),
  gstin: z.string().optional(),
  iec_code: z.string().optional(),
  city: z.string().optional(),
  state: z.string().optional(),
  country_code: z.string().length(2).default("IN"),
  default_currency_code: z.string().length(3).default("INR"),
  payment_terms_days: z.coerce.number().int().min(0).default(0),
});

type CustomerForm = z.infer<typeof customerSchema>;

export const CustomersPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [kycCustomerId, setKycCustomerId] = useState("");
  const [kycDocType, setKycDocType] = useState("GST_CERT");
  const [kycFile, setKycFile] = useState<File | null>(null);

  const { data: customers = [] } = useQuery({
    queryKey: ["customers"],
    queryFn: async () => (await apiClient.get<Customer[]>("/customers")).data,
  });

  const { register, handleSubmit, reset } = useForm<CustomerForm>({
    resolver: zodResolver(customerSchema),
    defaultValues: { country_code: "IN", default_currency_code: "INR", payment_terms_days: 0 },
  });

  const createMutation = useMutation({
    mutationFn: async (data: CustomerForm) =>
      apiClient.post("/customers", {
        ...data,
        gstin: data.gstin || undefined,
        iec_code: data.iec_code || undefined,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["customers"] });
      reset();
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const verifyKyc = useMutation({
    mutationFn: async ({ cid, docId, status }: { cid: string; docId: string; status: string }) =>
      apiClient.post(`/customers/${cid}/kyc-documents/${docId}/verify`, { status }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["customers"] }),
    onError: (e) => setError(extractApiError(e)),
  });

  const uploadKycMutation = useMutation({
    mutationFn: async () => {
      if (!kycCustomerId || !kycFile) {
        throw new Error("Select both a customer and a KYC document file.");
      }
      const formData = new FormData();
      formData.append("doc_type", kycDocType);
      formData.append("file", kycFile);
      return apiClient.post(`/customers/${kycCustomerId}/kyc-documents`, formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["customers"] });
      setKycFile(null);
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  return (
    <div>
      <PageHeader title="Customers & KYC" subtitle="Manage Indian exporters, GSTIN, DGFT IEC, commercial terms, and KYC verification" />
      <ErrorBanner message={error} />

      {hasPermission("customers:write") && (
        <form onSubmit={handleSubmit((d) => createMutation.mutate(d))} className="erp-card p-4 mb-6">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-600 mb-3">Register Customer</h2>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <div>
              <label className="erp-label">Customer Code *</label>
              <input className="erp-input" placeholder="CUST-SRT-01" {...register("customer_code")} />
            </div>
            <div>
              <label className="erp-label">Legal Name *</label>
              <input className="erp-input" placeholder="Legal entity name" {...register("legal_name")} />
            </div>
            <div>
              <label className="erp-label">GSTIN (15-char)</label>
              <input className="erp-input" placeholder="24AAAAA0000A1Z5" {...register("gstin")} />
            </div>
            <div>
              <label className="erp-label">IEC (10-char)</label>
              <input className="erp-input" placeholder="0512345678" {...register("iec_code")} />
            </div>
            <div>
              <label className="erp-label">City</label>
              <input className="erp-input" placeholder="Surat" {...register("city")} />
            </div>
            <div>
              <label className="erp-label">State</label>
              <input className="erp-input" placeholder="Gujarat" {...register("state")} />
            </div>
            <div>
              <label className="erp-label">Currency</label>
              <input className="erp-input" {...register("default_currency_code")} />
            </div>
            <div className="flex items-end">
              <button type="submit" disabled={createMutation.isPending} className="erp-btn-primary w-full">
                Create Customer
              </button>
            </div>
          </div>
        </form>
      )}

      {(hasPermission("customers:write") || hasPermission("customers:verify_kyc")) && (
        <div className="erp-card p-4 mb-6">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-600 mb-3">Upload Customer KYC Document</h2>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3 items-end">
            <div>
              <label className="erp-label">Customer *</label>
              <select
                className="erp-input"
                value={kycCustomerId}
                onChange={(e) => setKycCustomerId(e.target.value)}
              >
                <option value="">Select Customer</option>
                {customers.map((c) => (
                  <option key={c.id} value={c.id}>{c.customer_code} - {c.legal_name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="erp-label">Document Type *</label>
              <select
                className="erp-input"
                value={kycDocType}
                onChange={(e) => setKycDocType(e.target.value)}
              >
                <option value="GST_CERT">GST Certificate</option>
                <option value="IEC_CERT">DGFT IEC Certificate</option>
                <option value="PAN_CARD">PAN Card</option>
                <option value="AD_CODE_LETTER">AD Code Letter</option>
                <option value="KYC_FORM">Signed KYC Form</option>
                <option value="OTHER">Other Supporting KYC</option>
              </select>
            </div>
            <div>
              <label className="erp-label">File *</label>
              <input
                type="file"
                className="erp-input text-xs"
                onChange={(e) => setKycFile(e.target.files?.[0] || null)}
              />
            </div>
            <button
              type="button"
              disabled={uploadKycMutation.isPending}
              onClick={() => uploadKycMutation.mutate()}
              className="erp-btn-primary"
            >
              Upload KYC File
            </button>
          </div>
        </div>
      )}

      <div className="erp-card overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase">
            <tr>
              <th className="px-4 py-2.5">Code</th>
              <th className="px-4 py-2.5">Legal Name</th>
              <th className="px-4 py-2.5">GSTIN / IEC</th>
              <th className="px-4 py-2.5">City</th>
              <th className="px-4 py-2.5">KYC Status</th>
              <th className="px-4 py-2.5">KYC Documents</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {customers.map((c) => (
              <tr key={c.id} className="hover:bg-slate-50">
                <td className="px-4 py-3 font-mono font-medium">{c.customer_code}</td>
                <td className="px-4 py-3 font-medium">
                  {c.legal_name} {c.is_test_data && <StatusBadge value="DEV_TEST_DATA" />}
                </td>
                <td className="px-4 py-3 font-mono text-slate-600">{c.gstin || "-"} / {c.iec_code || "-"}</td>
                <td className="px-4 py-3">{c.city || "-"}, {c.country_code}</td>
                <td className="px-4 py-3"><StatusBadge value={c.kyc_status} /></td>
                <td className="px-4 py-3 space-y-1">
                  {c.kyc_documents.length === 0 ? (
                    <span className="text-slate-400">None uploaded</span>
                  ) : (
                    c.kyc_documents.map((d) => (
                      <div key={d.id} className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          onClick={() =>
                            downloadAuthenticatedFile(
                              `/customers/${c.id}/kyc-documents/${d.id}/download`,
                              d.file_name
                            ).catch((e) => setError(extractApiError(e)))
                          }
                          className="text-[11px] font-medium text-slate-800 underline hover:text-slate-950"
                          title={`Download ${d.file_name}`}
                        >
                          {d.doc_type} ({d.file_name})
                        </button>
                        <StatusBadge value={d.verification_status} />
                        {hasPermission("customers:verify_kyc") && d.verification_status !== "VERIFIED" && (
                          <button
                            onClick={() => verifyKyc.mutate({ cid: c.id, docId: d.id, status: "VERIFIED" })}
                            className="text-[11px] text-emerald-700 underline"
                          >
                            Verify
                          </button>
                        )}
                        {hasPermission("customers:verify_kyc") && d.verification_status !== "REJECTED" && (
                          <button
                            onClick={() => verifyKyc.mutate({ cid: c.id, docId: d.id, status: "REJECTED" })}
                            className="text-[11px] text-rose-700 underline"
                          >
                            Reject
                          </button>
                        )}
                      </div>
                    ))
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
