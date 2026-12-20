import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { apiClient, exportRowsToCsv, extractApiError } from "../api/client";
import type { Port, Shipment } from "../api/types";
import { ErrorBanner, FilterToolbar, PageHeader, StatusBadge } from "../components/ui";
import { useAuth } from "../auth/AuthContext";

export const ShipmentsPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [carrierRef, setCarrierRef] = useState("");
  const [vesselName, setVesselName] = useState("");
  const [voyageNumber, setVoyageNumber] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  // LCL Consolidation state
  const [cPolId, setCPolId] = useState("");
  const [cPodId, setCPodId] = useState("");
  const [cMbl, setCMbl] = useState("");
  const [cCont, setCCont] = useState("");
  const [cCost, setCCost] = useState("0.00");
  const [selectedConsoleId, setSelectedConsoleId] = useState("");
  const [assignConsoleId, setAssignConsoleId] = useState("");
  const [assignShipmentId, setAssignShipmentId] = useState("");

  const { data: shipments = [] } = useQuery({
    queryKey: ["shipments"],
    queryFn: async () => (await apiClient.get<Shipment[]>("/shipments")).data,
  });
  const { data: bookings = [] } = useQuery({
    queryKey: ["bookings"],
    queryFn: async () => (await apiClient.get("/bookings")).data,
    enabled: hasPermission("bookings:read"),
  });
  const { data: ports = [] } = useQuery({
    queryKey: ["ports"],
    queryFn: async () => (await apiClient.get<Port[]>("/master/ports")).data,
  });
  const { data: consolidations = [] } = useQuery({
    queryKey: ["consolidations"],
    queryFn: async () => (await apiClient.get("/consolidations")).data,
    enabled: hasPermission("shipments:read"),
  });
  const { data: consoleDetail } = useQuery({
    queryKey: ["consolidation-detail", selectedConsoleId],
    queryFn: async () => (await apiClient.get(`/consolidations/${selectedConsoleId}`)).data,
    enabled: Boolean(selectedConsoleId),
  });

  const confirmBooking = useMutation({
    mutationFn: async (bookingId: string) =>
      apiClient.post(`/bookings/${bookingId}/confirm`, {
        carrier_booking_ref: carrierRef,
        vessel_name: vesselName || null,
        voyage_number: voyageNumber || null,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["bookings"] });
      qc.invalidateQueries({ queryKey: ["shipments"] });
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const createConsole = useMutation({
    mutationFn: async () =>
      apiClient.post("/consolidations", {
        pol_id: cPolId,
        pod_id: cPodId,
        mbl_number: cMbl || null,
        container_number: cCont || null,
        container_type: "40HC",
        total_master_cost_inr: cCost || "0.00",
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["consolidations"] });
      setCMbl("");
      setCCont("");
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const assignToConsole = useMutation({
    mutationFn: async () =>
      apiClient.post(`/consolidations/${assignConsoleId}/assign-shipments`, {
        shipment_ids: [assignShipmentId],
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["consolidations"] });
      qc.invalidateQueries({ queryKey: ["consolidation-detail"] });
      qc.invalidateQueries({ queryKey: ["shipments"] });
      setAssignShipmentId("");
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const pendingBookings = bookings.filter((b: any) => b.status === "PENDING_CARRIER");

  return (
    <div>
      <PageHeader
        title="Bookings, Active Shipments & LCL Consolidation"
        subtitle="Confirm carrier bookings, manage active FCL/LCL export shipments, and allocate LCL master container costs"
      />
      <ErrorBanner message={error} />

      {pendingBookings.length > 0 && hasPermission("bookings:write") && (
        <div className="erp-card p-4 mb-6">
          <h2 className="text-xs font-semibold uppercase text-slate-600 mb-3">Pending Carrier Bookings</h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5 mb-3">
            <input className="erp-input" placeholder="Carrier Booking Ref *" value={carrierRef} onChange={(e) => setCarrierRef(e.target.value)} />
            <input className="erp-input" placeholder="Vessel Name" value={vesselName} onChange={(e) => setVesselName(e.target.value)} />
            <input className="erp-input" placeholder="Voyage Number" value={voyageNumber} onChange={(e) => setVoyageNumber(e.target.value)} />
          </div>
          <div className="space-y-2">
            {pendingBookings.map((b: any) => (
              <div key={b.id} className="flex items-center justify-between border border-slate-200 rounded p-2.5 text-xs">
                <span className="font-mono font-medium">{b.booking_number}</span>
                <button
                  onClick={() => confirmBooking.mutate(b.id)}
                  disabled={!carrierRef}
                  className="erp-btn-primary py-1"
                >
                  Confirm Booking & Create Shipment
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="erp-card overflow-x-auto mb-6">
        <FilterToolbar
          search={search}
          onSearchChange={setSearch}
          placeholder="Search shipment #, vessel, booking ref..."
          statusFilter={statusFilter}
          onStatusFilterChange={setStatusFilter}
          statuses={["BOOKED", "GATE_IN", "CUSTOMS_CLEARED", "IN_TRANSIT", "ARRIVED_POD", "DELIVERED"]}
          onExportCsv={() =>
            exportRowsToCsv(
              "shipments.csv",
              ["Shipment Ref", "Origin", "Destination", "Incoterm", "Vessel", "Booking Ref", "Status"],
              shipments.map((s) => [
                s.shipment_reference,
                s.origin_city,
                s.destination_city,
                s.incoterm,
                s.vessel_name || "TBA",
                s.carrier_booking_ref || "-",
                s.status,
              ])
            )
          }
        />
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase">
            <tr>
              <th className="px-4 py-2.5">Shipment Ref</th>
              <th className="px-4 py-2.5">Route</th>
              <th className="px-4 py-2.5">Vessel / Voyage</th>
              <th className="px-4 py-2.5">Booking Ref</th>
              <th className="px-4 py-2.5">Containers</th>
              <th className="px-4 py-2.5">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {shipments
              .filter((s) => {
                const q = search.toLowerCase();
                const matchQ =
                  !q ||
                  s.shipment_reference.toLowerCase().includes(q) ||
                  (s.vessel_name || "").toLowerCase().includes(q) ||
                  (s.carrier_booking_ref || "").toLowerCase().includes(q);
                const matchSt = !statusFilter || s.status === statusFilter;
                return matchQ && matchSt;
              })
              .map((s) => (
              <tr key={s.id} className="hover:bg-slate-50">
                <td className="px-4 py-3 font-mono font-semibold">
                  <Link to={`/shipments/${s.id}`} className="underline text-slate-900">
                    {s.shipment_reference}
                  </Link>
                </td>
                <td className="px-4 py-3">{s.origin_city} → {s.destination_city} ({s.incoterm})</td>
                <td className="px-4 py-3">{s.vessel_name || "TBA"} / {s.voyage_number || "-"}</td>
                <td className="px-4 py-3 font-mono">{s.carrier_booking_ref || "-"}</td>
                <td className="px-4 py-3 font-mono">{s.containers.length}</td>
                <td className="px-4 py-3"><StatusBadge value={s.status} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {hasPermission("shipments:write") && (
        <div className="erp-card p-4">
          <h2 className="text-xs font-semibold uppercase text-slate-600 mb-3">LCL Master Consolidation Console</h2>
          <div className="grid grid-cols-1 md:grid-cols-6 gap-2.5 mb-3">
            <select className="erp-input" value={cPolId} onChange={(e) => setCPolId(e.target.value)}>
              <option value="">POL *</option>
              {ports.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.unlocode})</option>)}
            </select>
            <select className="erp-input" value={cPodId} onChange={(e) => setCPodId(e.target.value)}>
              <option value="">POD *</option>
              {ports.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.unlocode})</option>)}
            </select>
            <input className="erp-input" placeholder="Master BL #" value={cMbl} onChange={(e) => setCMbl(e.target.value)} />
            <input className="erp-input" placeholder="Console Container #" value={cCont} onChange={(e) => setCCont(e.target.value)} />
            <input className="erp-input" placeholder="Master Cost (INR)" value={cCost} onChange={(e) => setCCost(e.target.value)} />
            <button onClick={() => createConsole.mutate()} disabled={!cPolId || !cPodId} className="erp-btn-primary">
              Create Console
            </button>
          </div>

          {consolidations.length > 0 && (
            <>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5 pt-3 border-t border-slate-200 mb-3">
                <select className="erp-input" value={assignConsoleId} onChange={(e) => setAssignConsoleId(e.target.value)}>
                  <option value="">Select Console Group *</option>
                  {consolidations.map((g: any) => (
                    <option key={g.id} value={g.id}>{g.consolidation_ref} ({g.container_number || "TBA"})</option>
                  ))}
                </select>
                <select className="erp-input" value={assignShipmentId} onChange={(e) => setAssignShipmentId(e.target.value)}>
                  <option value="">Select Shipment to Consolidate *</option>
                  {shipments.map((s) => (
                    <option key={s.id} value={s.id}>{s.shipment_reference} ({s.shipment_type})</option>
                  ))}
                </select>
                <button
                  onClick={() => assignToConsole.mutate()}
                  disabled={!assignConsoleId || !assignShipmentId}
                  className="erp-btn-secondary"
                >
                  Assign Shipment to Console
                </button>
              </div>

              <div className="flex flex-wrap gap-2 text-xs">
                {consolidations.map((g: any) => (
                  <button
                    key={g.id}
                    type="button"
                    onClick={() => setSelectedConsoleId(g.id)}
                    className={`border rounded px-3 py-1.5 font-mono ${
                      selectedConsoleId === g.id ? "border-slate-900 bg-slate-100 font-semibold" : "border-slate-200"
                    }`}
                  >
                    {g.consolidation_ref} • {g.status} • {g.total_master_cost_inr} INR
                  </button>
                ))}
              </div>

              {consoleDetail && (
                <div className="mt-3 border border-slate-200 rounded p-3 bg-slate-50 text-xs">
                  <div className="font-semibold mb-2">
                    Prorated Master Cost Allocation ({consoleDetail.allocation_basis} basis)
                  </div>
                  {consoleDetail.shipments.length === 0 ? (
                    <div className="text-slate-500">No shipments assigned to this console yet.</div>
                  ) : (
                    consoleDetail.shipments.map((m: any) => (
                      <div key={m.shipment_id} className="flex justify-between font-mono py-1 border-b border-slate-200">
                        <span>{m.shipment_reference} ({m.volume_cbm} CBM / {m.gross_weight_kg} KG)</span>
                        <strong>{m.allocated_master_cost_inr} INR</strong>
                      </div>
                    ))
                  )}
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
};
