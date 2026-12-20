import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { apiClient, downloadAuthenticatedFile, extractApiError } from "../api/client";
import type { Shipment } from "../api/types";
import { ErrorBanner, PageHeader, StatusBadge } from "../components/ui";
import { useAuth } from "../auth/AuthContext";

export const DocumentsPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [shipmentId, setShipmentId] = useState("");
  const [docType, setDocType] = useState("HOUSE_BL");
  const [docNumber, setDocNumber] = useState("");
  const [signatory, setSignatory] = useState("");
  const [reviseDoc, setReviseDoc] = useState<any | null>(null);
  const [revDocNumber, setRevDocNumber] = useState("");
  const [revReason, setRevReason] = useState("");
  const [officialDoc, setOfficialDoc] = useState<any | null>(null);
  const [officialNumber, setOfficialNumber] = useState("");
  const [officialReason, setOfficialReason] = useState("Carrier / Authority official issue");
  const [officialVisible, setOfficialVisible] = useState(true);
  const [officialFile, setOfficialFile] = useState<File | null>(null);

  const { data: documents = [] } = useQuery({
    queryKey: ["documents"],
    queryFn: async () => (await apiClient.get("/documents")).data,
  });
  const { data: templates = [] } = useQuery({
    queryKey: ["doc-templates"],
    queryFn: async () => (await apiClient.get("/documents/templates")).data,
  });
  const { data: shipments = [] } = useQuery({
    queryKey: ["shipments"],
    queryFn: async () => (await apiClient.get<Shipment[]>("/shipments")).data,
  });

  const createDraft = useMutation({
    mutationFn: async () =>
      apiClient.post("/documents", {
        shipment_id: shipmentId,
        doc_type: docType,
        document_number: docNumber || null,
        structured_data: docNumber ? { bl_number: docNumber, invoice_number: docNumber } : {},
        customer_visible: false,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["documents"] });
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const approveDoc = useMutation({
    mutationFn: async (id: string) => apiClient.post(`/documents/${id}/approve`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["documents"] });
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const issueDoc = useMutation({
    mutationFn: async (doc: any) =>
      apiClient.post(`/documents/${doc.id}/issue`, {
        document_number: doc.document_number || docNumber || `ISS-${doc.current_version}`,
        signed_by_name: signatory || "Authorized Signatory",
        customer_visible: true,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["documents"] });
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const reviseMutation = useMutation({
    mutationFn: async () => {
      if (!reviseDoc) return;
      return apiClient.post(`/documents/${reviseDoc.id}/versions`, {
        document_number: revDocNumber || reviseDoc.document_number || null,
        structured_data: revDocNumber
          ? { bl_number: revDocNumber, invoice_number: revDocNumber }
          : reviseDoc.versions?.[reviseDoc.versions.length - 1]?.structured_data || {},
        change_reason: revReason,
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["documents"] });
      setReviseDoc(null);
      setRevReason("");
      setRevDocNumber("");
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const uploadOfficialMutation = useMutation({
    mutationFn: async () => {
      if (!officialDoc || !officialFile) {
        throw new Error("Select a document and PDF/file to upload.");
      }
      const formData = new FormData();
      formData.append("document_number", officialNumber);
      formData.append("change_reason", officialReason);
      formData.append("customer_visible", String(officialVisible));
      formData.append("file", officialFile);
      return apiClient.post(`/documents/${officialDoc.id}/upload-official`, formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["documents"] });
      setOfficialDoc(null);
      setOfficialNumber("");
      setOfficialFile(null);
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const downloadVersion = async (docId: string, versionNo: number, fileName: string) => {
    try {
      await downloadAuthenticatedFile(`/documents/${docId}/versions/${versionNo}/download`, fileName);
    } catch (e) {
      setError(extractApiError(e));
    }
  };

  return (
    <div>
      <PageHeader
        title="Shipping Documents & Templates"
        subtitle="Controlled drafting, validation, internal approval, official issuance, and versioned PDF generation"
      />
      <ErrorBanner message={error} />

      {hasPermission("documents:write") && (
        <div className="erp-card p-4 mb-6">
          <h2 className="text-xs font-semibold uppercase text-slate-600 mb-3">Generate Document Draft</h2>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <select className="erp-input" value={shipmentId} onChange={(e) => setShipmentId(e.target.value)}>
              <option value="">Select Shipment *</option>
              {shipments.map((s) => <option key={s.id} value={s.id}>{s.shipment_reference}</option>)}
            </select>
            <select className="erp-input" value={docType} onChange={(e) => setDocType(e.target.value)}>
              {templates.map((t: any) => <option key={t.template_code} value={t.doc_type}>{t.title}</option>)}
            </select>
            <input className="erp-input" placeholder="Document Number (optional in draft)" value={docNumber} onChange={(e) => setDocNumber(e.target.value)} />
            <button onClick={() => createDraft.mutate()} disabled={!shipmentId} className="erp-btn-primary">
              Create Draft PDF
            </button>
          </div>
          {hasPermission("documents:issue") && (
            <div className="mt-3 flex items-center gap-2">
              <input className="erp-input max-w-xs" placeholder="Authorized Signatory Name (for Issuance)" value={signatory} onChange={(e) => setSignatory(e.target.value)} />
            </div>
          )}
        </div>
      )}

      {reviseDoc && hasPermission("documents:write") && (
        <div className="erp-card p-4 mb-6 bg-slate-50">
          <h2 className="text-xs font-semibold uppercase text-slate-700 mb-3">
            Create Audited Revision for {reviseDoc.doc_type.replace(/_/g, " ")} (Current v{reviseDoc.current_version})
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <input
              className="erp-input"
              placeholder="Updated Document Number"
              value={revDocNumber}
              onChange={(e) => setRevDocNumber(e.target.value)}
            />
            <input
              className="erp-input"
              placeholder="Mandatory Audit Reason *"
              value={revReason}
              onChange={(e) => setRevReason(e.target.value)}
            />
            <div className="flex gap-2">
              <button
                onClick={() => reviseMutation.mutate()}
                disabled={!revReason || reviseMutation.isPending}
                className="erp-btn-primary"
              >
                Save Revision
              </button>
              <button onClick={() => setReviseDoc(null)} className="erp-btn-secondary">Cancel</button>
            </div>
          </div>
        </div>
      )}

      {officialDoc && hasPermission("documents:issue") && (
        <div className="erp-card p-4 mb-6 bg-slate-50">
          <h2 className="text-xs font-semibold uppercase text-slate-700 mb-3">
            Upload Official Carrier / Government PDF for {officialDoc.doc_type.replace(/_/g, " ")}
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-5 gap-3 items-center">
            <input
              className="erp-input"
              placeholder="Official Doc # (e.g. MBL/LEO #) *"
              value={officialNumber}
              onChange={(e) => setOfficialNumber(e.target.value)}
            />
            <input
              className="erp-input"
              placeholder="Audit Reason *"
              value={officialReason}
              onChange={(e) => setOfficialReason(e.target.value)}
            />
            <input
              type="file"
              className="erp-input text-xs"
              onChange={(e) => setOfficialFile(e.target.files?.[0] || null)}
            />
            <label className="flex items-center gap-2 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={officialVisible}
                onChange={(e) => setOfficialVisible(e.target.checked)}
              />
              Visible to Customer
            </label>
            <div className="flex gap-2">
              <button
                onClick={() => uploadOfficialMutation.mutate()}
                disabled={!officialNumber || !officialReason || !officialFile || uploadOfficialMutation.isPending}
                className="erp-btn-primary"
              >
                Release Official
              </button>
              <button onClick={() => setOfficialDoc(null)} className="erp-btn-secondary">Cancel</button>
            </div>
          </div>
        </div>
      )}

      <div className="erp-card overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase">
            <tr>
              <th className="px-4 py-2.5">Type</th>
              <th className="px-4 py-2.5">Document #</th>
              <th className="px-4 py-2.5">Issuing Authority</th>
              <th className="px-4 py-2.5">Version</th>
              <th className="px-4 py-2.5">Status</th>
              <th className="px-4 py-2.5">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {documents.map((d: any) => {
              const latest = d.versions?.[d.versions.length - 1];
              return (
                <tr key={d.id}>
                  <td className="px-4 py-3 font-medium">{d.doc_type.replace(/_/g, " ")}</td>
                  <td className="px-4 py-3 font-mono">{d.document_number || "UNASSIGNED"}</td>
                  <td className="px-4 py-3 text-slate-600">{d.issuing_authority}</td>
                  <td className="px-4 py-3 font-mono">v{d.current_version}</td>
                  <td className="px-4 py-3"><StatusBadge value={d.issuance_status} /></td>
                  <td className="px-4 py-3 flex flex-wrap gap-1.5">
                    {latest && (
                      <button
                        onClick={() => downloadVersion(d.id, latest.version_no, latest.file_name)}
                        className="erp-btn-secondary py-1 px-2"
                      >
                        <Download className="h-3 w-3" /> PDF
                      </button>
                    )}
                    {hasPermission("documents:approve") && d.issuance_status !== "APPROVED_INTERNAL" && d.issuance_status !== "OFFICIALLY_ISSUED" && (
                      <button onClick={() => approveDoc.mutate(d.id)} className="erp-btn-primary py-1 px-2">
                        Approve
                      </button>
                    )}
                    {hasPermission("documents:issue") && d.issuance_status === "APPROVED_INTERNAL" && (
                      <button onClick={() => issueDoc.mutate(d)} className="erp-btn-primary py-1 px-2">
                        Issue Officially
                      </button>
                    )}
                    {hasPermission("documents:write") && d.issuance_status !== "CANCELLED" && (
                      <button
                        onClick={() => {
                          setReviseDoc(d);
                          setRevDocNumber(d.document_number || "");
                          setOfficialDoc(null);
                        }}
                        className="erp-btn-secondary py-1 px-2"
                      >
                        Revise
                      </button>
                    )}
                    {hasPermission("documents:issue") && d.issuance_status !== "CANCELLED" && (
                      <button
                        onClick={() => {
                          setOfficialDoc(d);
                          setOfficialNumber(d.document_number || "");
                          setReviseDoc(null);
                        }}
                        className="erp-btn-secondary py-1 px-2"
                      >
                        Upload Official
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
};
