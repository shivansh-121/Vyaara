import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { apiClient, downloadAuthenticatedFile, exportRowsToCsv, extractApiError } from "../api/client";
import type { Shipment, Vendor } from "../api/types";
import { ErrorBanner, FilterToolbar, PageHeader, StatusBadge } from "../components/ui";
import { useAuth } from "../auth/AuthContext";

export const FinancePage: React.FC = () => {
  const { hasPermission } = useAuth();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [shipmentId, setShipmentId] = useState("");
  const [desc, setDesc] = useState("");
  const [unitPrice, setUnitPrice] = useState("");
  const [taxRate, setTaxRate] = useState("18.000");
  const [taxRegime, setTaxRegime] = useState("INTER_STATE_IGST");
  const [placeOfSupply, setPlaceOfSupply] = useState("Gujarat");
  const [lutNumber, setLutNumber] = useState("");
  const [invSearch, setInvSearch] = useState("");
  const [invStatusFilter, setInvStatusFilter] = useState("");

  // Payment form
  const [payInvoiceId, setPayInvoiceId] = useState("");
  const [payAmount, setPayAmount] = useState("");
  const [payMethod, setPayMethod] = useState("NEFT");
  const [payRef, setPayRef] = useState("");

  // Vendor bill form
  const [vbShipmentId, setVbShipmentId] = useState("");
  const [vbVendorId, setVbVendorId] = useState("");
  const [vbNumber, setVbNumber] = useState("");
  const [vbSubtotal, setVbSubtotal] = useState("");

  // Vendor payout form
  const [payoutBillId, setPayoutBillId] = useState("");
  const [payoutAmount, setPayoutAmount] = useState("");
  const [payoutMethod, setPayoutMethod] = useState("NEFT");
  const [payoutRef, setPayoutRef] = useState("");

  // Credit / Debit note adjustment form
  const [adjInvoiceId, setAdjInvoiceId] = useState("");
  const [adjType, setAdjType] = useState<"CREDIT_NOTE" | "DEBIT_NOTE">("CREDIT_NOTE");
  const [adjReason, setAdjReason] = useState("");
  const [adjDesc, setAdjDesc] = useState("");
  const [adjAmount, setAdjAmount] = useState("");

  // Expense form
  const [expShipmentId, setExpShipmentId] = useState("");
  const [expVendorId, setExpVendorId] = useState("");
  const [expCategory, setExpCategory] = useState("THC");
  const [expDesc, setExpDesc] = useState("");
  const [expAmount, setExpAmount] = useState("");

  const { data: invoices = [] } = useQuery({
    queryKey: ["invoices"],
    queryFn: async () => (await apiClient.get("/finance/invoices")).data,
  });
  const { data: paymentProofs = [] } = useQuery({
    queryKey: ["payment-proofs"],
    queryFn: async () => (await apiClient.get("/finance/payment-proofs")).data,
  });
  const { data: vendorBills = [] } = useQuery({
    queryKey: ["vendor-bills"],
    queryFn: async () => (await apiClient.get("/finance/vendor-bills")).data,
  });
  const { data: expenses = [] } = useQuery({
    queryKey: ["expenses"],
    queryFn: async () => (await apiClient.get("/finance/expenses")).data,
  });
  const { data: payments = [] } = useQuery({
    queryKey: ["payments"],
    queryFn: async () => (await apiClient.get("/finance/payments")).data,
  });
  const { data: shipments = [] } = useQuery({
    queryKey: ["shipments"],
    queryFn: async () => (await apiClient.get<Shipment[]>("/shipments")).data,
  });
  const { data: vendors = [] } = useQuery({
    queryKey: ["vendors"],
    queryFn: async () => (await apiClient.get<Vendor[]>("/master/vendors")).data,
    enabled: hasPermission("vendors:read"),
  });

  const today = new Date().toISOString().slice(0, 10);
  const due = new Date(Date.now() + 15 * 86400000).toISOString().slice(0, 10);

  const createInvoice = useMutation({
    mutationFn: async () =>
      apiClient.post("/finance/invoices", {
        shipment_id: shipmentId,
        currency_code: "INR",
        fx_rate_to_inr: "1.000000",
        tax_regime: taxRegime,
        place_of_supply_state: placeOfSupply || null,
        lut_number: taxRegime === "EXPORT_LUT_ZERO_RATED" ? lutNumber || null : null,
        issue_date: today,
        due_date: due,
        items: [{ description: desc, sac_code: "9965", quantity: "1", unit_price: unitPrice, tax_rate_percent: taxRate }],
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["invoices"] });
      setDesc("");
      setUnitPrice("");
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const decideProof = useMutation({
    mutationFn: async ({ id, decision }: { id: string; decision: "APPROVED" | "REJECTED" }) =>
      apiClient.post(`/finance/payment-proofs/${id}/decide`, {
        decision,
        rejection_reason: decision === "REJECTED" ? "UTR/amount verification failed; re-upload clear bank advice." : null,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["payment-proofs"] });
      qc.invalidateQueries({ queryKey: ["payments"] });
      qc.invalidateQueries({ queryKey: ["invoices"] });
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const issueInvoice = useMutation({
    mutationFn: async (id: string) => apiClient.post(`/finance/invoices/${id}/issue`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["invoices"] });
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const recordReceipt = useMutation({
    mutationFn: async () =>
      apiClient.post("/finance/payments", {
        direction: "INBOUND_RECEIPT",
        invoice_id: payInvoiceId,
        currency_code: "INR",
        amount: payAmount,
        fx_rate_to_inr: "1.000000",
        payment_method: payMethod,
        payment_date: today,
        bank_reference: payRef || null,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["payments"] });
      qc.invalidateQueries({ queryKey: ["invoices"] });
      setPayAmount("");
      setPayRef("");
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const createVendorBill = useMutation({
    mutationFn: async () =>
      apiClient.post("/finance/vendor-bills", {
        bill_number: vbNumber,
        vendor_id: vbVendorId,
        shipment_id: vbShipmentId,
        currency_code: "INR",
        fx_rate_to_inr: "1.000000",
        subtotal: vbSubtotal,
        tax_total: "0.00",
        bill_date: today,
        due_date: due,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["vendor-bills"] });
      setVbNumber("");
      setVbSubtotal("");
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const recordPayout = useMutation({
    mutationFn: async () =>
      apiClient.post("/finance/payments", {
        direction: "OUTBOUND_PAYOUT",
        vendor_bill_id: payoutBillId,
        currency_code: "INR",
        amount: payoutAmount,
        fx_rate_to_inr: "1.000000",
        payment_method: payoutMethod,
        payment_date: today,
        bank_reference: payoutRef || null,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["payments"] });
      qc.invalidateQueries({ queryKey: ["vendor-bills"] });
      setPayoutAmount("");
      setPayoutRef("");
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const createAdjustment = useMutation({
    mutationFn: async () =>
      apiClient.post(`/finance/invoices/${adjInvoiceId}/adjust`, {
        adjustment_type: adjType,
        issue_date: today,
        due_date: due,
        reason: adjReason,
        items: [
          {
            description: adjDesc,
            sac_code: "9965",
            quantity: "1",
            unit_price: adjAmount,
            tax_rate_percent: taxRate,
          },
        ],
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["invoices"] });
      setAdjReason("");
      setAdjDesc("");
      setAdjAmount("");
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const createExpense = useMutation({
    mutationFn: async () =>
      apiClient.post("/finance/expenses", {
        shipment_id: expShipmentId || null,
        vendor_id: expVendorId || null,
        category: expCategory,
        description: expDesc,
        currency_code: "INR",
        fx_rate_to_inr: "1.000000",
        amount: expAmount,
        incurred_date: today,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["expenses"] });
      setExpDesc("");
      setExpAmount("");
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const downloadPdf = async (inv: any) => {
    try {
      await downloadAuthenticatedFile(`/finance/invoices/${inv.id}/pdf`, `${inv.invoice_number}.pdf`);
    } catch (e) {
      setError(extractApiError(e));
    }
  };

  return (
    <div>
      <PageHeader
        title="Finance, Invoicing & Ledger"
        subtitle="Decimal-exact GST invoices (CGST/SGST/IGST/LUT), customer payment proofs, credit/debit adjustments, and reconciliation"
        actions={
          <button
            type="button"
            onClick={() =>
              downloadAuthenticatedFile("/finance/invoices/export/gstr1.csv", "vyaara_gstr1_invoices.csv").catch((e) =>
                setError(extractApiError(e))
              )
            }
            className="erp-btn-secondary"
          >
            <Download className="h-3.5 w-3.5" /> GSTR-1 Export CSV
          </button>
        }
      />
      <ErrorBanner message={error} />

      {hasPermission("finance:write") && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
          <div className="erp-card p-4">
            <h2 className="text-xs font-semibold uppercase text-slate-600 mb-3">Draft Customer Invoice</h2>
            <div className="grid grid-cols-2 gap-2.5">
              <select className="erp-input col-span-2" value={shipmentId} onChange={(e) => setShipmentId(e.target.value)}>
                <option value="">Select Shipment *</option>
                {shipments.map((s) => <option key={s.id} value={s.id}>{s.shipment_reference}</option>)}
              </select>
              <input className="erp-input col-span-2" placeholder="Line Description *" value={desc} onChange={(e) => setDesc(e.target.value)} />
              <input className="erp-input" placeholder="Amount (INR) *" value={unitPrice} onChange={(e) => setUnitPrice(e.target.value)} />
              <input className="erp-input" placeholder="GST Tax % (e.g. 18.000)" value={taxRate} onChange={(e) => setTaxRate(e.target.value)} />
              <select className="erp-input" value={taxRegime} onChange={(e) => setTaxRegime(e.target.value)}>
                <option value="INTER_STATE_IGST">Inter-State IGST</option>
                <option value="INTRA_STATE_CGST_SGST">Intra-State CGST + SGST</option>
                <option value="EXPORT_LUT_ZERO_RATED">Export under LUT (0% GST)</option>
              </select>
              <input className="erp-input" placeholder="Place of Supply State" value={placeOfSupply} onChange={(e) => setPlaceOfSupply(e.target.value)} />
              {taxRegime === "EXPORT_LUT_ZERO_RATED" && (
                <input className="erp-input col-span-2" placeholder="DGFT/GST LUT Reference #" value={lutNumber} onChange={(e) => setLutNumber(e.target.value)} />
              )}
              <button onClick={() => createInvoice.mutate()} disabled={!shipmentId || !desc || !unitPrice} className="erp-btn-primary col-span-2">
                Create Draft Invoice
              </button>
            </div>
          </div>

          <div className="erp-card p-4">
            <h2 className="text-xs font-semibold uppercase text-slate-600 mb-3">Record Customer Payment / Vendor Bill</h2>
            <div className="grid grid-cols-2 gap-2.5 mb-3">
              <select className="erp-input" value={payInvoiceId} onChange={(e) => setPayInvoiceId(e.target.value)}>
                <option value="">Issued Invoice *</option>
                {invoices.filter((i: any) => i.status === "ISSUED" || i.status === "PARTIALLY_PAID").map((i: any) => (
                  <option key={i.id} value={i.id}>{i.invoice_number} ({i.grand_total})</option>
                ))}
              </select>
              <input className="erp-input" placeholder="Receipt Amount *" value={payAmount} onChange={(e) => setPayAmount(e.target.value)} />
              <select className="erp-input" value={payMethod} onChange={(e) => setPayMethod(e.target.value)}>
                <option value="NEFT">NEFT</option>
                <option value="RTGS">RTGS</option>
                <option value="SWIFT_WIRE">SWIFT Wire</option>
                <option value="UPI">UPI</option>
              </select>
              <input className="erp-input" placeholder="UTR / Bank Ref" value={payRef} onChange={(e) => setPayRef(e.target.value)} />
              <button onClick={() => recordReceipt.mutate()} disabled={!payInvoiceId || !payAmount} className="erp-btn-secondary col-span-2">
                Record Inbound Receipt
              </button>
            </div>

            <div className="grid grid-cols-2 gap-2.5 pt-3 border-t border-slate-200">
              <select className="erp-input" value={vbShipmentId} onChange={(e) => setVbShipmentId(e.target.value)}>
                <option value="">Shipment for Vendor Bill</option>
                {shipments.map((s) => <option key={s.id} value={s.id}>{s.shipment_reference}</option>)}
              </select>
              <select className="erp-input" value={vbVendorId} onChange={(e) => setVbVendorId(e.target.value)}>
                <option value="">Vendor</option>
                {vendors.map((v) => <option key={v.id} value={v.id}>{v.legal_name}</option>)}
              </select>
              <input className="erp-input" placeholder="Vendor Bill #" value={vbNumber} onChange={(e) => setVbNumber(e.target.value)} />
              <input className="erp-input" placeholder="Cost Amount (INR)" value={vbSubtotal} onChange={(e) => setVbSubtotal(e.target.value)} />
              <button onClick={() => createVendorBill.mutate()} disabled={!vbShipmentId || !vbVendorId || !vbNumber || !vbSubtotal} className="erp-btn-secondary col-span-2">
                Post Vendor Bill
              </button>
            </div>
          </div>

          {hasPermission("finance:issue_invoice") && (
            <div className="erp-card p-4">
              <h2 className="text-xs font-semibold uppercase text-slate-600 mb-3">Issue Credit / Debit Note Adjustment</h2>
              <div className="grid grid-cols-2 gap-2.5">
                <select className="erp-input" value={adjInvoiceId} onChange={(e) => setAdjInvoiceId(e.target.value)}>
                  <option value="">Parent Issued Invoice *</option>
                  {invoices
                    .filter(
                      (i: any) =>
                        (i.invoice_type === "CUSTOMER_INVOICE" || i.invoice_type === "STANDARD") &&
                        i.status !== "DRAFT" &&
                        i.status !== "CANCELLED"
                    )
                    .map((i: any) => (
                      <option key={i.id} value={i.id}>{i.invoice_number} ({i.grand_total})</option>
                    ))}
                </select>
                <select className="erp-input" value={adjType} onChange={(e) => setAdjType(e.target.value as "CREDIT_NOTE" | "DEBIT_NOTE")}>
                  <option value="CREDIT_NOTE">CREDIT NOTE</option>
                  <option value="DEBIT_NOTE">DEBIT NOTE</option>
                </select>
                <input className="erp-input col-span-2" placeholder="Audit Reason (min 3 chars) *" value={adjReason} onChange={(e) => setAdjReason(e.target.value)} />
                <input className="erp-input" placeholder="Line Description *" value={adjDesc} onChange={(e) => setAdjDesc(e.target.value)} />
                <input className="erp-input" placeholder="Amount (INR before GST) *" value={adjAmount} onChange={(e) => setAdjAmount(e.target.value)} />
                <button
                  onClick={() => createAdjustment.mutate()}
                  disabled={!adjInvoiceId || !adjReason || !adjDesc || !adjAmount || createAdjustment.isPending}
                  className="erp-btn-primary col-span-2"
                >
                  Issue {adjType === "CREDIT_NOTE" ? "Credit Note" : "Debit Note"}
                </button>
              </div>
            </div>
          )}

          <div className="erp-card p-4">
            <h2 className="text-xs font-semibold uppercase text-slate-600 mb-3">Direct Expense & Vendor Payout</h2>
            <div className="grid grid-cols-2 gap-2.5 mb-3">
              <select className="erp-input" value={expShipmentId} onChange={(e) => setExpShipmentId(e.target.value)}>
                <option value="">Shipment (optional)</option>
                {shipments.map((s) => <option key={s.id} value={s.id}>{s.shipment_reference}</option>)}
              </select>
              <select className="erp-input" value={expVendorId} onChange={(e) => setExpVendorId(e.target.value)}>
                <option value="">Vendor (optional)</option>
                {vendors.map((v) => <option key={v.id} value={v.id}>{v.legal_name}</option>)}
              </select>
              <input className="erp-input" placeholder="Category (e.g. THC)" value={expCategory} onChange={(e) => setExpCategory(e.target.value)} />
              <input className="erp-input" placeholder="Amount (INR) *" value={expAmount} onChange={(e) => setExpAmount(e.target.value)} />
              <input className="erp-input col-span-2" placeholder="Expense Description *" value={expDesc} onChange={(e) => setExpDesc(e.target.value)} />
              <button
                onClick={() => createExpense.mutate()}
                disabled={!expCategory || !expDesc || !expAmount || createExpense.isPending}
                className="erp-btn-secondary col-span-2"
              >
                Record Expense
              </button>
            </div>

            <div className="grid grid-cols-2 gap-2.5 pt-3 border-t border-slate-200">
              <select className="erp-input" value={payoutBillId} onChange={(e) => setPayoutBillId(e.target.value)}>
                <option value="">Open Vendor Bill *</option>
                {vendorBills.filter((b: any) => b.status !== "PAID").map((b: any) => (
                  <option key={b.id} value={b.id}>{b.bill_number} ({b.grand_total})</option>
                ))}
              </select>
              <input className="erp-input" placeholder="Payout Amount *" value={payoutAmount} onChange={(e) => setPayoutAmount(e.target.value)} />
              <select className="erp-input" value={payoutMethod} onChange={(e) => setPayoutMethod(e.target.value)}>
                <option value="NEFT">NEFT</option>
                <option value="RTGS">RTGS</option>
                <option value="SWIFT_WIRE">SWIFT Wire</option>
                <option value="UPI">UPI</option>
              </select>
              <input className="erp-input" placeholder="Bank / UTR Ref" value={payoutRef} onChange={(e) => setPayoutRef(e.target.value)} />
              <button
                onClick={() => recordPayout.mutate()}
                disabled={!payoutBillId || !payoutAmount || recordPayout.isPending}
                className="erp-btn-secondary col-span-2"
              >
                Record Vendor Payout
              </button>
            </div>
          </div>
        </div>
      )}

      {paymentProofs.length > 0 && (
        <div className="erp-card p-4 mb-6">
          <h2 className="text-xs font-semibold uppercase text-slate-600 mb-3">
            Customer Remittance Proofs ({paymentProofs.length})
          </h2>
          <div className="space-y-2 text-xs">
            {paymentProofs.map((pr: any) => (
              <div key={pr.id} className="flex flex-wrap items-center justify-between gap-2 border border-slate-200 rounded p-2.5">
                <div>
                  <span className="font-mono font-semibold">UTR: {pr.utr_reference}</span> ({pr.payment_method}) •{" "}
                  <span className="font-mono">{pr.amount} {pr.currency_code}</span> • {pr.payment_date}
                  {pr.notes && <div className="text-slate-500">{pr.notes}</div>}
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge value={pr.status} />
                  {pr.receipt_file_name && (
                    <button
                      type="button"
                      onClick={() =>
                        downloadAuthenticatedFile(`/finance/payment-proofs/${pr.id}/download`, pr.receipt_file_name).catch((e) =>
                          setError(extractApiError(e))
                        )
                      }
                      className="erp-btn-secondary py-1 px-2"
                    >
                      Receipt
                    </button>
                  )}
                  {pr.status === "PENDING_VERIFICATION" && hasPermission("finance:write") && (
                    <>
                      <button
                        onClick={() => decideProof.mutate({ id: pr.id, decision: "APPROVED" })}
                        className="erp-btn-primary py-1 px-2"
                      >
                        Approve & Post Receipt
                      </button>
                      <button
                        onClick={() => decideProof.mutate({ id: pr.id, decision: "REJECTED" })}
                        className="erp-btn-danger py-1 px-2"
                      >
                        Reject
                      </button>
                    </>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="erp-card overflow-x-auto mb-6">
        <div className="flex items-center justify-between px-4 py-3 border-b border-slate-200">
          <h2 className="text-xs font-semibold uppercase text-slate-600">Customer Invoices & Adjustments</h2>
        </div>
        <FilterToolbar
          search={invSearch}
          onSearchChange={setInvSearch}
          placeholder="Filter by invoice # or GST regime..."
          statusFilter={invStatusFilter}
          onStatusFilterChange={setInvStatusFilter}
          statuses={["DRAFT", "ISSUED", "PARTIALLY_PAID", "PAID", "CANCELLED"]}
          onExportCsv={() =>
            exportRowsToCsv(
              "invoices.csv",
              ["Invoice #", "Type", "Regime", "Subtotal", "CGST", "SGST", "IGST", "Grand Total", "Paid", "Status"],
              invoices.map((inv: any) => [
                inv.invoice_number,
                inv.invoice_type,
                inv.tax_regime,
                inv.subtotal,
                inv.cgst_total,
                inv.sgst_total,
                inv.igst_total,
                inv.grand_total,
                inv.paid_amount,
                inv.status,
              ])
            )
          }
        />
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase">
            <tr>
              <th className="px-4 py-2.5">Invoice #</th>
              <th className="px-4 py-2.5">Type / GST Regime</th>
              <th className="px-4 py-2.5">Tax Split</th>
              <th className="px-4 py-2.5">Grand Total</th>
              <th className="px-4 py-2.5">Paid</th>
              <th className="px-4 py-2.5">Status</th>
              <th className="px-4 py-2.5">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {invoices
              .filter((inv: any) => {
                const matchQ =
                  !invSearch ||
                  inv.invoice_number.toLowerCase().includes(invSearch.toLowerCase()) ||
                  (inv.tax_regime || "").toLowerCase().includes(invSearch.toLowerCase());
                const matchSt = !invStatusFilter || inv.status === invStatusFilter;
                return matchQ && matchSt;
              })
              .map((inv: any) => (
                <tr key={inv.id}>
                  <td className="px-4 py-3 font-mono font-semibold">{inv.invoice_number}</td>
                  <td className="px-4 py-3">
                    <StatusBadge value={inv.invoice_type} />
                    <div className="text-[10px] text-slate-500 mt-0.5">{inv.tax_regime?.replace(/_/g, " ")}</div>
                  </td>
                  <td className="px-4 py-3 font-mono text-[11px]">
                    C:{inv.cgst_total || "0.00"} S:{inv.sgst_total || "0.00"} I:{inv.igst_total || "0.00"}
                  </td>
                  <td className="px-4 py-3 font-mono">{inv.grand_total} {inv.currency_code}</td>
                  <td className="px-4 py-3 font-mono">{inv.paid_amount}</td>
                  <td className="px-4 py-3"><StatusBadge value={inv.status} /></td>
                  <td className="px-4 py-3 flex gap-2">
                    <button onClick={() => downloadPdf(inv)} className="erp-btn-secondary py-1 px-2">
                      <Download className="h-3 w-3" /> PDF
                    </button>
                    {inv.status === "DRAFT" && hasPermission("finance:issue_invoice") && (
                      <button onClick={() => issueInvoice.mutate(inv.id)} className="erp-btn-primary py-1 px-2">
                        Issue Invoice
                      </button>
                    )}
                  </td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="erp-card p-4">
          <h3 className="text-xs font-semibold uppercase text-slate-600 mb-2">Vendor Bills ({vendorBills.length})</h3>
          {vendorBills.map((b: any) => (
            <div key={b.id} className="border-b border-slate-100 py-2 text-xs flex justify-between font-mono">
              <span>{b.bill_number}</span>
              <span>{b.grand_total} {b.currency_code} ({b.status})</span>
            </div>
          ))}
        </div>
        <div className="erp-card p-4">
          <h3 className="text-xs font-semibold uppercase text-slate-600 mb-2">Direct Expenses ({expenses.length})</h3>
          {expenses.map((ex: any) => (
            <div key={ex.id} className="border-b border-slate-100 py-2 text-xs flex justify-between font-mono">
              <span>{ex.category}: {ex.description}</span>
              <span>{ex.amount_inr} INR</span>
            </div>
          ))}
        </div>
        <div className="erp-card p-4">
          <h3 className="text-xs font-semibold uppercase text-slate-600 mb-2">Payments ({payments.length})</h3>
          {payments.map((p: any) => (
            <div key={p.id} className="border-b border-slate-100 py-2 text-xs flex justify-between font-mono">
              <span>{p.payment_reference} ({p.direction})</span>
              <span>{p.amount} {p.currency_code}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
