import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { apiClient, extractApiError } from "../api/client";
import type { Shipment } from "../api/types";
import { ErrorBanner, PageHeader, StatusBadge } from "../components/ui";
import { useAuth } from "../auth/AuthContext";

const SHIPMENT_STATUSES = [
  "BOOKED",
  "STUFFING",
  "GATE_IN",
  "CUSTOMS_IN_PROGRESS",
  "CUSTOMS_CLEARED",
  "LOADED_ON_VESSEL",
  "IN_TRANSIT",
  "ARRIVED_POD",
  "DISCHARGED",
  "DELIVERED",
  "CLOSED",
];

function toDatetimeLocal(iso?: string | null): string {
  if (!iso) return "";
  return iso.slice(0, 16);
}

export const ShipmentDetailsPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const { hasPermission } = useAuth();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);

  const [contNo, setContNo] = useState("");
  const [contType, setContType] = useState("20GP");
  const [sealNo, setSealNo] = useState("");
  const [vgmKg, setVgmKg] = useState("");
  const [freeDaysPol, setFreeDaysPol] = useState("7");
  const [freeDaysPod, setFreeDaysPod] = useState("7");

  const [msCode, setMsCode] = useState("GATE_IN_POL");
  const [msTitle, setMsTitle] = useState("");
  const [msLoc, setMsLoc] = useState("");

  const [vesselName, setVesselName] = useState("");
  const [voyageNumber, setVoyageNumber] = useState("");
  const [bookingRef, setBookingRef] = useState("");
  const [etdInput, setEtdInput] = useState("");
  const [etaInput, setEtaInput] = useState("");
  const [shipStatus, setShipStatus] = useState("BOOKED");

  const { data: shipment } = useQuery({
    queryKey: ["shipment", id],
    queryFn: async () => (await apiClient.get<Shipment>(`/shipments/${id}`)).data,
    enabled: Boolean(id),
  });

  const { data: tracking } = useQuery({
    queryKey: ["shipment-tracking", id],
    queryFn: async () => (await apiClient.get(`/shipments/${id}/tracking`)).data,
    enabled: Boolean(id),
  });

  const { data: profit } = useQuery({
    queryKey: ["profitability", id],
    queryFn: async () => (await apiClient.get(`/finance/shipments/${id}/profitability`)).data,
    enabled: Boolean(id) && hasPermission("finance:read"),
  });

  useEffect(() => {
    if (!shipment) return;
    setVesselName(shipment.vessel_name || "");
    setVoyageNumber(shipment.voyage_number || "");
    setBookingRef(shipment.carrier_booking_ref || "");
    setEtdInput(toDatetimeLocal(shipment.etd));
    setEtaInput(toDatetimeLocal(shipment.eta));
    setShipStatus(shipment.status);
  }, [shipment]);

  const updateShipment = useMutation({
    mutationFn: async () =>
      apiClient.patch(`/shipments/${id}`, {
        vessel_name: vesselName || null,
        voyage_number: voyageNumber || null,
        carrier_booking_ref: bookingRef || null,
        etd: etdInput ? new Date(etdInput).toISOString() : null,
        eta: etaInput ? new Date(etaInput).toISOString() : null,
        status: shipStatus,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["shipment", id] });
      qc.invalidateQueries({ queryKey: ["shipment-tracking", id] });
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const addContainer = useMutation({
    mutationFn: async () =>
      apiClient.post(`/shipments/${id}/containers`, {
        container_number: contNo,
        container_type: contType,
        seal_number: sealNo || null,
        vgm_weight_kg: vgmKg || null,
        packages_count: shipment?.total_packages || 0,
        gross_weight_kg: shipment?.total_gross_weight_kg || "0.00",
        free_days_pol: Number(freeDaysPol) || 7,
        free_days_pod: Number(freeDaysPod) || 7,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["shipment", id] });
      qc.invalidateQueries({ queryKey: ["shipment-tracking", id] });
      setContNo("");
      setSealNo("");
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const markContainerEvent = useMutation({
    mutationFn: async ({ cid, field }: { cid: string; field: string }) =>
      apiClient.patch(`/shipments/${id}/containers/${cid}`, {
        [field]: new Date().toISOString(),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["shipment", id] });
      qc.invalidateQueries({ queryKey: ["shipment-tracking", id] });
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const addMilestone = useMutation({
    mutationFn: async () =>
      apiClient.post(`/shipments/${id}/milestones`, {
        milestone_code: msCode,
        title: msTitle,
        location: msLoc,
        event_time: new Date().toISOString(),
        is_actual: true,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["shipment", id] });
      setMsTitle("");
      setMsLoc("");
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  if (!shipment) return <div className="text-xs text-slate-500">Loading shipment dossier...</div>;

  return (
    <div>
      <PageHeader
        title={`Shipment ${shipment.shipment_reference}`}
        subtitle={`${shipment.shipper_name} → ${shipment.consignee_name} | ${shipment.origin_city} → ${shipment.destination_city}`}
        actions={<StatusBadge value={shipment.status} />}
      />
      <ErrorBanner message={error} />

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
        <div className="erp-card p-4 text-xs space-y-1">
          <div className="font-semibold text-slate-600 uppercase">Carrier & Vessel</div>
          <div>Booking Ref: <span className="font-mono">{shipment.carrier_booking_ref || "TBA"}</span></div>
          <div>Vessel / Voyage: {shipment.vessel_name || "TBA"} / {shipment.voyage_number || "-"}</div>
          <div>Incoterm: <span className="font-mono">{shipment.incoterm}</span></div>
          <div>ETD: <span className="font-mono">{shipment.etd ? new Date(shipment.etd).toLocaleString() : "TBA"}</span></div>
          <div>ETA: <span className="font-mono">{shipment.eta ? new Date(shipment.eta).toLocaleString() : "TBA"}</span></div>
          {tracking && (
            <>
              <div>Customs Status: <StatusBadge value={tracking.customs_clearance_status || "NOT_STARTED"} /></div>
              <div>Carrier API: <StatusBadge value={tracking.carrier_api_state} /></div>
            </>
          )}
        </div>
        <div className="erp-card p-4 text-xs space-y-1">
          <div className="font-semibold text-slate-600 uppercase">Cargo Summary</div>
          <div>{shipment.cargo_description}</div>
          <div>Packages: <span className="font-mono">{shipment.total_packages}</span></div>
          <div>Gross Weight: <span className="font-mono">{shipment.total_gross_weight_kg} KG</span></div>
        </div>
        {profit && (
          <div className="erp-card p-4 text-xs space-y-1">
            <div className="font-semibold text-slate-600 uppercase">Shipment P&L (INR)</div>
            <div>Net Revenue: <span className="font-mono">{profit.net_revenue_inr}</span></div>
            <div>Total Cost: <span className="font-mono">{profit.total_cost_inr}</span></div>
            <div>Gross Profit: <span className="font-mono font-semibold text-emerald-700">{profit.gross_profit_inr} ({profit.margin_percent}%)</span></div>
          </div>
        )}
      </div>

      {hasPermission("shipments:write") && (
        <div className="erp-card p-4 mb-6">
          <h2 className="text-xs font-semibold uppercase text-slate-600 mb-3">Update Vessel, Schedule & Operational Status</h2>
          <div className="grid grid-cols-1 md:grid-cols-6 gap-2.5">
            <div>
              <label className="erp-label">Carrier Booking Ref</label>
              <input className="erp-input" value={bookingRef} onChange={(e) => setBookingRef(e.target.value)} />
            </div>
            <div>
              <label className="erp-label">Vessel Name</label>
              <input className="erp-input" value={vesselName} onChange={(e) => setVesselName(e.target.value)} />
            </div>
            <div>
              <label className="erp-label">Voyage #</label>
              <input className="erp-input" value={voyageNumber} onChange={(e) => setVoyageNumber(e.target.value)} />
            </div>
            <div>
              <label className="erp-label">ETD</label>
              <input className="erp-input" type="datetime-local" value={etdInput} onChange={(e) => setEtdInput(e.target.value)} />
            </div>
            <div>
              <label className="erp-label">ETA</label>
              <input className="erp-input" type="datetime-local" value={etaInput} onChange={(e) => setEtaInput(e.target.value)} />
            </div>
            <div>
              <label className="erp-label">Operational Status</label>
              <select className="erp-input" value={shipStatus} onChange={(e) => setShipStatus(e.target.value)}>
                {SHIPMENT_STATUSES.map((st) => (
                  <option key={st} value={st}>{st}</option>
                ))}
              </select>
            </div>
          </div>
          <div className="mt-3 flex justify-end">
            <button onClick={() => updateShipment.mutate()} disabled={updateShipment.isPending} className="erp-btn-primary">
              Save Shipment Update
            </button>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="erp-card p-4">
          <h2 className="text-sm font-semibold mb-3">Containers, Seals & Detention Free Days</h2>
          {hasPermission("shipments:write") && (
            <div className="grid grid-cols-2 gap-2 mb-4">
              <input className="erp-input" placeholder="Container # (MSKU1234567)" value={contNo} onChange={(e) => setContNo(e.target.value)} />
              <input className="erp-input" placeholder="Type (20GP)" value={contType} onChange={(e) => setContType(e.target.value)} />
              <input className="erp-input" placeholder="Seal #" value={sealNo} onChange={(e) => setSealNo(e.target.value)} />
              <input className="erp-input" placeholder="VGM Weight (KG)" value={vgmKg} onChange={(e) => setVgmKg(e.target.value)} />
              <input className="erp-input" placeholder="POL Free Days (e.g. 7)" value={freeDaysPol} onChange={(e) => setFreeDaysPol(e.target.value)} />
              <input className="erp-input" placeholder="POD Free Days (e.g. 7)" value={freeDaysPod} onChange={(e) => setFreeDaysPod(e.target.value)} />
              <button onClick={() => addContainer.mutate()} className="erp-btn-primary col-span-2">Assign Container</button>
            </div>
          )}
          <div className="space-y-2 text-xs">
            {shipment.containers.map((c: any) => {
              const det = tracking?.container_detention?.find((d: any) => d.container_number === c.container_number);
              return (
                <div key={c.id} className="border border-slate-200 rounded p-2.5 space-y-1.5">
                  <div className="flex justify-between font-mono">
                    <span>{c.container_number} ({c.container_type})</span>
                    <span>Seal: {c.seal_number || "-"} | VGM: {c.vgm_weight_kg || "-"} KG</span>
                  </div>
                  <div className="text-[11px] text-slate-600 flex flex-wrap gap-2">
                    <span>POL Free: {c.free_days_pol ?? 7}d (Elapsed: {det?.elapsed_pol_days ?? "-"})</span>
                    <span>POD Free: {c.free_days_pod ?? 7}d (Elapsed: {det?.elapsed_pod_days ?? "-"})</span>
                    {(det?.pol_over_free_days || det?.pod_over_free_days) && <StatusBadge value="HOLD" />}
                  </div>
                  {hasPermission("shipments:write") && (
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      <button
                        type="button"
                        onClick={() => markContainerEvent.mutate({ cid: c.id, field: "gate_out_empty_at" })}
                        className="erp-btn-secondary py-0.5 px-2 text-[11px]"
                      >
                        Empty Out
                      </button>
                      <button
                        type="button"
                        onClick={() => markContainerEvent.mutate({ cid: c.id, field: "gate_in_pol_at" })}
                        className="erp-btn-secondary py-0.5 px-2 text-[11px]"
                      >
                        POL Gate-In
                      </button>
                      <button
                        type="button"
                        onClick={() => markContainerEvent.mutate({ cid: c.id, field: "discharged_pod_at" })}
                        className="erp-btn-secondary py-0.5 px-2 text-[11px]"
                      >
                        POD Discharge
                      </button>
                      <button
                        type="button"
                        onClick={() => markContainerEvent.mutate({ cid: c.id, field: "empty_returned_at" })}
                        className="erp-btn-secondary py-0.5 px-2 text-[11px]"
                      >
                        Empty Returned
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        <div className="erp-card p-4">
          <h2 className="text-sm font-semibold mb-3">Verified Milestones (No Simulated Events)</h2>
          {hasPermission("shipments:write") && (
            <div className="grid grid-cols-1 gap-2 mb-4">
              <select className="erp-input" value={msCode} onChange={(e) => setMsCode(e.target.value)}>
                <option value="EMPTY_CONTAINER_PICKUP">EMPTY_CONTAINER_PICKUP</option>
                <option value="FACTORY_STUFFING">FACTORY_STUFFING</option>
                <option value="GATE_IN_POL">GATE_IN_POL</option>
                <option value="CUSTOMS_CLEARED_LEO">CUSTOMS_CLEARED_LEO</option>
                <option value="VESSEL_LOADED">VESSEL_LOADED</option>
                <option value="VESSEL_DEPARTED">VESSEL_DEPARTED</option>
                <option value="VESSEL_ARRIVED_POD">VESSEL_ARRIVED_POD</option>
                <option value="DISCHARGED">DISCHARGED</option>
                <option value="DELIVERED">DELIVERED</option>
              </select>
              <input className="erp-input" placeholder="Event Title" value={msTitle} onChange={(e) => setMsTitle(e.target.value)} />
              <input className="erp-input" placeholder="Location" value={msLoc} onChange={(e) => setMsLoc(e.target.value)} />
              <button onClick={() => addMilestone.mutate()} className="erp-btn-primary">Record Verified Milestone</button>
            </div>
          )}
          <div className="space-y-2 text-xs">
            {shipment.milestones.map((m) => (
              <div key={m.id} className="border-l-2 border-slate-900 pl-3 py-1">
                <div className="font-semibold">{m.title} <StatusBadge value={m.source} /></div>
                <div className="text-slate-500">{m.location} • {new Date(m.event_time).toLocaleString()}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
