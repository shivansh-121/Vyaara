import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { Download } from "lucide-react";
import { apiClient, downloadAuthenticatedFile, exportRowsToCsv, extractApiError } from "../api/client";
import type { Enquiry, Port, Quotation } from "../api/types";
import { ErrorBanner, FilterToolbar, PageHeader, StatusBadge } from "../components/ui";
import { useAuth } from "../auth/AuthContext";

export const QuotationsPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const [searchParams] = useSearchParams();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [selectedQuote, setSelectedQuote] = useState<Quotation | null>(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  const [enquiryId, setEnquiryId] = useState("");
  const [originPortId, setOriginPortId] = useState("");
  const [destPortId, setDestPortId] = useState("");

  useEffect(() => {
    const eq = searchParams.get("enquiryId");
    const pol = searchParams.get("polId");
    const pod = searchParams.get("podId");
    if (eq) setEnquiryId(eq);
    if (pol) setOriginPortId(pol);
    if (pod) setDestPortId(pod);
  }, [searchParams]);
  const [quoteCurrency, setQuoteCurrency] = useState("INR");
  const [markupPercent, setMarkupPercent] = useState("10.00");
  const [validUntil, setValidUntil] = useState(
    new Date(Date.now() + 14 * 86400000).toISOString().slice(0, 10)
  );

  const { data: quotations = [] } = useQuery({
    queryKey: ["quotations"],
    queryFn: async () => (await apiClient.get<Quotation[]>("/quotations")).data,
  });
  const { data: enquiries = [] } = useQuery({
    queryKey: ["enquiries"],
    queryFn: async () => (await apiClient.get<Enquiry[]>("/enquiries")).data,
    enabled: hasPermission("enquiries:read"),
  });
  const { data: ports = [] } = useQuery({
    queryKey: ["ports"],
    queryFn: async () => (await apiClient.get<Port[]>("/master/ports")).data,
  });

  const calculateQuote = useMutation({
    mutationFn: async () =>
      (
        await apiClient.post<Quotation>("/quotations/calculate", {
          enquiry_id: enquiryId,
          origin_port_id: originPortId,
          destination_port_id: destPortId,
          quote_currency: quoteCurrency,
          markup_percent: markupPercent,
          valid_until: validUntil,
        })
      ).data,
    onSuccess: (q) => {
      qc.invalidateQueries({ queryKey: ["quotations"] });
      setSelectedQuote(q);
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const actionMutation = useMutation({
    mutationFn: async ({ url, body }: { url: string; body?: any }) => (await apiClient.post(url, body)).data,
    onSuccess: (updated) => {
      qc.invalidateQueries({ queryKey: ["quotations"] });
      qc.invalidateQueries({ queryKey: ["bookings"] });
      if (updated?.id && updated?.quotation_number && selectedQuote?.id === updated.id) {
        setSelectedQuote(updated);
      }
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const recalculateQuote = useMutation({
    mutationFn: async (q: Quotation) =>
      (
        await apiClient.post<Quotation>(`/quotations/${q.id}/recalculate`, {
          enquiry_id: q.enquiry_id,
          origin_port_id: q.origin_port_id,
          destination_port_id: q.destination_port_id,
          quote_currency: quoteCurrency || q.currency_code,
          markup_percent: markupPercent,
          valid_until: validUntil || q.valid_until,
        })
      ).data,
    onSuccess: (updated) => {
      qc.invalidateQueries({ queryKey: ["quotations"] });
      setSelectedQuote(updated);
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const downloadPdf = async (q: Quotation) => {
    try {
      await downloadAuthenticatedFile(`/quotations/${q.id}/pdf`, `${q.quotation_number}_v${q.current_version}.pdf`);
    } catch (e) {
      setError(extractApiError(e));
    }
  };

  return (
    <div>
      <PageHeader
        title="Quotations & Deterministic Pricing"
        subtitle="Generates versioned commercial quotations using Decimal backend logic; incomplete or unverified quotes cannot confirm"
      />
      <ErrorBanner message={error} />

      {hasPermission("quotations:write") && (
        <div className="erp-card p-4 mb-6">
          <h2 className="text-xs font-semibold uppercase text-slate-600 mb-3">Calculate Quotation from Enquiry</h2>
          <div className="grid grid-cols-1 md:grid-cols-6 gap-3">
            <select className="erp-input" value={enquiryId} onChange={(e) => setEnquiryId(e.target.value)}>
              <option value="">Select Enquiry *</option>
              {enquiries.map((e) => (
                <option key={e.id} value={e.id}>{e.enquiry_number} ({e.incoterm})</option>
              ))}
            </select>
            <select className="erp-input" value={originPortId} onChange={(e) => setOriginPortId(e.target.value)}>
              <option value="">POL *</option>
              {ports.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.unlocode})</option>)}
            </select>
            <select className="erp-input" value={destPortId} onChange={(e) => setDestPortId(e.target.value)}>
              <option value="">POD *</option>
              {ports.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.unlocode})</option>)}
            </select>
            <select className="erp-input" value={quoteCurrency} onChange={(e) => setQuoteCurrency(e.target.value)}>
              {[
                ["INR", "₹"], ["USD", "$"], ["AED", "د.إ"], ["EUR", "€"], ["GBP", "£"],
                ["SAR", "﷼"], ["QAR", "﷼"], ["KWD", "د.ك"], ["OMR", "﷼"], ["BHD", ".د.ب"],
                ["JPY", "¥"], ["CNY", "¥"], ["HKD", "HK$"], ["SGD", "S$"], ["KRW", "₩"],
                ["AUD", "A$"], ["NZD", "NZ$"], ["CAD", "C$"], ["CHF", "Fr"], ["SEK", "kr"],
                ["NOK", "kr"], ["DKK", "kr"], ["ZAR", "R"], ["BRL", "R$"], ["MXN", "MX$"],
                ["TRY", "₺"], ["THB", "฿"], ["MYR", "RM"], ["IDR", "Rp"], ["PHP", "₱"],
              ].map(([code, sym]) => (
                <option key={code} value={code}>{sym} {code}</option>
              ))}
            </select>
            <input className="erp-input" placeholder="Markup %" value={markupPercent} onChange={(e) => setMarkupPercent(e.target.value)} />
            <input className="erp-input" type="date" title="Valid Until" value={validUntil} onChange={(e) => setValidUntil(e.target.value)} />
            <button onClick={() => calculateQuote.mutate()} disabled={!enquiryId || !originPortId || !destPortId || !validUntil} className="erp-btn-primary md:col-span-6">
              Calculate Offer
            </button>
          </div>
        </div>
      )}

      <div className="erp-card overflow-x-auto mb-6">
        <FilterToolbar
          search={search}
          onSearchChange={setSearch}
          placeholder="Search quote # or incoterm..."
          statusFilter={statusFilter}
          onStatusFilterChange={setStatusFilter}
          statuses={["DRAFT", "PENDING_APPROVAL", "APPROVED_INTERNAL", "SENT", "ACCEPTED", "REJECTED", "EXPIRED"]}
          onExportCsv={() =>
            exportRowsToCsv(
              "quotations.csv",
              ["Quote #", "Version", "Incoterm", "Currency", "Grand Total", "Completeness", "Status", "Valid Until"],
              quotations.map((q) => [
                q.quotation_number,
                q.current_version,
                q.incoterm,
                q.currency_code,
                q.grand_total,
                q.completeness_status,
                q.offer_status,
                q.valid_until,
              ])
            )
          }
        />
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase">
            <tr>
              <th className="px-4 py-2.5">Quote #</th>
              <th className="px-4 py-2.5">Incoterm</th>
              <th className="px-4 py-2.5">Grand Total</th>
              <th className="px-4 py-2.5">Completeness</th>
              <th className="px-4 py-2.5">Offer Status</th>
              <th className="px-4 py-2.5">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {quotations
              .filter((q) => {
                const s = search.toLowerCase();
                const matchQ =
                  !s || q.quotation_number.toLowerCase().includes(s) || q.incoterm.toLowerCase().includes(s);
                const matchSt = !statusFilter || q.offer_status === statusFilter;
                return matchQ && matchSt;
              })
              .map((q) => (
              <tr key={q.id} className="hover:bg-slate-50">
                <td className="px-4 py-3 font-mono font-medium">
                  <button onClick={() => setSelectedQuote(q)} className="underline text-slate-900">
                    {q.quotation_number} v{q.current_version}
                  </button>
                </td>
                <td className="px-4 py-3 font-mono">{q.incoterm}</td>
                <td className="px-4 py-3 font-mono font-semibold">{q.grand_total} {q.currency_code}</td>
                <td className="px-4 py-3"><StatusBadge value={q.completeness_status} /></td>
                <td className="px-4 py-3"><StatusBadge value={q.offer_status} /></td>
                <td className="px-4 py-3 flex flex-wrap gap-1.5">
                  <button onClick={() => downloadPdf(q)} className="erp-btn-secondary py-1 px-2">
                    <Download className="h-3 w-3" /> PDF
                  </button>
                  {q.offer_status === "PENDING_APPROVAL" && hasPermission("quotations:approve") && (
                    <button onClick={() => actionMutation.mutate({ url: `/quotations/${q.id}/approve` })} className="erp-btn-primary py-1 px-2">
                      Approve
                    </button>
                  )}
                  {q.offer_status === "APPROVED_INTERNAL" && hasPermission("quotations:write") && (
                    <button onClick={() => actionMutation.mutate({ url: `/quotations/${q.id}/send` })} className="erp-btn-primary py-1 px-2">
                      Send
                    </button>
                  )}
                  {q.offer_status !== "ACCEPTED" && hasPermission("quotations:write") && (
                    <button
                      onClick={() => recalculateQuote.mutate(q)}
                      disabled={recalculateQuote.isPending}
                      className="erp-btn-secondary py-1 px-2"
                    >
                      Recalculate
                    </button>
                  )}
                  {q.offer_status === "SENT" && hasPermission("quotations:accept") && (
                    <>
                      <button
                        onClick={() => actionMutation.mutate({ url: `/quotations/${q.id}/decision`, body: { decision: "ACCEPTED" } })}
                        className="erp-btn-primary py-1 px-2"
                      >
                        Mark Accepted
                      </button>
                      <button
                        onClick={() => actionMutation.mutate({ url: `/quotations/${q.id}/decision`, body: { decision: "REJECTED" } })}
                        className="erp-btn-danger py-1 px-2"
                      >
                        Decline
                      </button>
                    </>
                  )}
                  {q.offer_status === "ACCEPTED" && hasPermission("bookings:write") && (
                    <button
                      onClick={() => actionMutation.mutate({ url: "/bookings", body: { quotation_id: q.id } })}
                      className="erp-btn-primary py-1 px-2"
                    >
                      Create Booking
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {selectedQuote && (
        <div className="erp-card p-4">
          <h3 className="text-sm font-semibold mb-2">
            Itemized Breakdown — {selectedQuote.quotation_number} ({selectedQuote.is_confirmed_offer ? "Confirmed Offer" : "Provisional / Unverified"})
          </h3>
          <table className="w-full text-left text-xs border border-slate-200">
            <thead className="bg-slate-50">
              <tr>
                <th className="p-2">Code</th>
                <th className="p-2">Description</th>
                <th className="p-2">Status</th>
                <th className="p-2">Source</th>
                <th className="p-2">FX</th>
                <th className="p-2">Sell</th>
                <th className="p-2">Tax</th>
                <th className="p-2">Total</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 font-mono">
              {selectedQuote.items.filter((i) => i.version_no === selectedQuote.current_version).map((i) => (
                <tr key={i.id}>
                  <td className="p-2">{i.charge_code}</td>
                  <td className="p-2 font-sans">{i.description}</td>
                  <td className="p-2 font-sans"><StatusBadge value={i.inclusion_status} /></td>
                  <td className="p-2 font-sans text-[11px]">{i.source_reference}</td>
                  <td className="p-2">{i.fx_rate}</td>
                  <td className="p-2">{i.sell_amount}</td>
                  <td className="p-2">{i.tax_amount}</td>
                  <td className="p-2 font-semibold">{i.total_amount}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="mt-3 grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
            <div className="bg-slate-50 p-2.5 rounded border border-slate-200">
              <div className="font-semibold mb-1">Included Services</div>
              <div>{selectedQuote.included_services?.join(", ") || "None"}</div>
            </div>
            <div className="bg-slate-50 p-2.5 rounded border border-slate-200">
              <div className="font-semibold mb-1">Excluded Services</div>
              <div>{selectedQuote.excluded_services?.join(", ") || "None"}</div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
