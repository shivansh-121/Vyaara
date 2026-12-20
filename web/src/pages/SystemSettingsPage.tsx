import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient, extractApiError } from "../api/client";
import type { CompanySettings } from "../api/types";
import { ErrorBanner, PageHeader } from "../components/ui";
import { useAuth } from "../auth/AuthContext";

export const SystemSettingsPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [form, setForm] = useState<any>({});
  const [logoFile, setLogoFile] = useState<File | null>(null);

  const { data: company } = useQuery({
    queryKey: ["company-settings"],
    queryFn: async () => (await apiClient.get<CompanySettings>("/settings/company")).data,
  });

  useEffect(() => {
    if (company) {
      setForm({
        legal_name: company.legal_name || "",
        trade_name: company.trade_name || "",
        registered_address: company.registered_address || "",
        city: company.city || "",
        state: company.state || "",
        country_code: company.country_code || "IN",
        gstin: company.gstin || "",
        iec_code: company.iec_code || "",
        pan: company.pan || "",
        bank_name: company.bank_name || "",
        bank_account_name: company.bank_account_name || "",
        bank_account_number: company.bank_account_number || "",
        bank_ifsc: company.bank_ifsc || "",
        bank_swift: company.bank_swift || "",
        default_currency_code: company.default_currency_code,
        quotation_prefix: company.quotation_prefix,
        invoice_prefix: company.invoice_prefix,
        shipment_prefix: company.shipment_prefix,
        booking_prefix: company.booking_prefix,
        enquiry_prefix: company.enquiry_prefix,
        default_rounding_mode: company.default_rounding_mode,
        default_payment_terms: company.default_payment_terms || "",
        min_margin_percent: company.min_margin_percent,
        approval_amount_threshold: company.approval_amount_threshold,
      });
    }
  }, [company]);

  const saveMutation = useMutation({
    mutationFn: async () =>
      apiClient.put("/settings/company", {
        ...form,
        gstin: form.gstin || null,
        iec_code: form.iec_code || null,
        pan: form.pan || null,
        supported_currencies: company?.supported_currencies?.length ? company.supported_currencies : ["INR", "USD", "AED"],
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["company-settings"] });
      setSavedMsg("Company configuration saved and audited.");
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const logoMutation = useMutation({
    mutationFn: async () => {
      if (!logoFile) throw new Error("Choose a logo file first.");
      const formData = new FormData();
      formData.append("file", logoFile);
      return apiClient.post("/settings/company/logo", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["company-settings"] });
      setLogoFile(null);
      setSavedMsg("Company logo uploaded and linked for PDF headers.");
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const field = (label: string, key: string) => (
    <div>
      <label className="erp-label">{label}</label>
      <input
        className="erp-input"
        value={form[key] ?? ""}
        onChange={(e) => setForm((f: any) => ({ ...f, [key]: e.target.value }))}
      />
    </div>
  );

  return (
    <div>
      <PageHeader title="System & Company Configuration" subtitle="Configure legal entity, GSTIN, IEC, bank remittance, numbering prefixes, and approval thresholds" />
      <ErrorBanner message={error} />
      {savedMsg && <div className="mb-4 rounded border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800">{savedMsg}</div>}

      <div className="erp-card p-5 space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {field("Company Legal Name *", "legal_name")}
          {field("Trade Name", "trade_name")}
          {field("GSTIN (15-char)", "gstin")}
          {field("IEC Code (10-char)", "iec_code")}
          {field("PAN (10-char)", "pan")}
          {field("City *", "city")}
          {field("State *", "state")}
          {field("Default Currency", "default_currency_code")}
          {field("Rounding Policy", "default_rounding_mode")}
        </div>
        {field("Registered Office Address *", "registered_address")}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          {field("Bank Name", "bank_name")}
          {field("Account Holder Name", "bank_account_name")}
          {field("Account Number", "bank_account_number")}
          {field("IFSC", "bank_ifsc")}
          {field("SWIFT", "bank_swift")}
          {field("Quotation Prefix", "quotation_prefix")}
          {field("Invoice Prefix", "invoice_prefix")}
          {field("Min Margin %", "min_margin_percent")}
          {field("Approval Amount Threshold", "approval_amount_threshold")}
        </div>
        {hasPermission("settings:write") && (
          <div className="flex flex-wrap items-center justify-between gap-4 pt-3 border-t border-slate-200">
            <button onClick={() => saveMutation.mutate()} className="erp-btn-primary">
              Save Company Configuration
            </button>
            <div className="flex items-center gap-2 text-xs">
              <span className="text-slate-600">
                Logo: <span className="font-mono">{company?.logo_object_key || "Not uploaded"}</span>
              </span>
              <input
                type="file"
                accept="image/png,image/jpeg,application/pdf"
                className="erp-input text-xs max-w-xs"
                onChange={(e) => setLogoFile(e.target.files?.[0] || null)}
              />
              <button
                type="button"
                disabled={!logoFile || logoMutation.isPending}
                onClick={() => logoMutation.mutate()}
                className="erp-btn-secondary"
              >
                Upload Logo
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
