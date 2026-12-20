import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { apiClient, extractApiError } from "../api/client";
import type { Vendor } from "../api/types";
import { ErrorBanner, PageHeader, StatusBadge } from "../components/ui";
import { useAuth } from "../auth/AuthContext";

export const VendorsPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);

  const { data: vendors = [] } = useQuery({
    queryKey: ["vendors"],
    queryFn: async () => (await apiClient.get<Vendor[]>("/master/vendors")).data,
  });

  const { register, handleSubmit, reset } = useForm({
    defaultValues: { vendor_code: "", legal_name: "", vendor_type: "CHA", email: "", currency_code: "INR", payment_terms_days: 30 },
  });

  const createVendor = useMutation({
    mutationFn: async (data: any) => apiClient.post("/master/vendors", data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["vendors"] });
      reset();
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  return (
    <div>
      <PageHeader title="Vendors & Customs Brokers" subtitle="Manage CHA partners, inland transporters, CFS operators, and co-loaders" />
      <ErrorBanner message={error} />

      {hasPermission("vendors:write") && (
        <form onSubmit={handleSubmit((d) => createVendor.mutate(d))} className="erp-card p-4 mb-6">
          <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
            <div>
              <label className="erp-label">Vendor Code *</label>
              <input className="erp-input" required placeholder="VND-CHA-01" {...register("vendor_code")} />
            </div>
            <div>
              <label className="erp-label">Legal Name *</label>
              <input className="erp-input" required placeholder="Vendor legal name" {...register("legal_name")} />
            </div>
            <div>
              <label className="erp-label">Vendor Type</label>
              <select className="erp-input" {...register("vendor_type")}>
                <option value="CHA">CHA (Customs Broker)</option>
                <option value="TRANSPORTER">Transporter</option>
                <option value="CFS">CFS</option>
                <option value="CO_LOADER">Co-Loader</option>
                <option value="INSURANCE">Insurance</option>
                <option value="OTHER">Other</option>
              </select>
            </div>
            <div>
              <label className="erp-label">Email</label>
              <input className="erp-input" type="email" {...register("email")} />
            </div>
            <div className="flex items-end">
              <button type="submit" className="erp-btn-primary w-full">Add Vendor</button>
            </div>
          </div>
        </form>
      )}

      <div className="erp-card overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase">
            <tr>
              <th className="px-4 py-2.5">Code</th>
              <th className="px-4 py-2.5">Legal Name</th>
              <th className="px-4 py-2.5">Type</th>
              <th className="px-4 py-2.5">Currency</th>
              <th className="px-4 py-2.5">Terms (Days)</th>
              <th className="px-4 py-2.5">Email</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {vendors.map((v) => (
              <tr key={v.id}>
                <td className="px-4 py-3 font-mono font-medium">{v.vendor_code}</td>
                <td className="px-4 py-3 font-medium">{v.legal_name}</td>
                <td className="px-4 py-3"><StatusBadge value={v.vendor_type} /></td>
                <td className="px-4 py-3 font-mono">{v.currency_code}</td>
                <td className="px-4 py-3">{v.payment_terms_days}</td>
                <td className="px-4 py-3 text-slate-600">{v.email || "-"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
