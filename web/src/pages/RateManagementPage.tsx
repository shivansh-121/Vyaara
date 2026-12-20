import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient, exportRowsToCsv, extractApiError } from "../api/client";
import type { Carrier, Customer, Port, RateCard } from "../api/types";
import { ErrorBanner, FilterToolbar, PageHeader, StatusBadge } from "../components/ui";
import { useAuth } from "../auth/AuthContext";

type DraftComponent = {
  charge_code: string;
  charge_name: string;
  category: string;
  calc_basis: string;
  unit_rate: string;
  min_amount: string;
  currency_code: string;
  tax_rate_percent: string;
  is_estimated: boolean;
};

const DEFAULT_RATE_COMPONENTS: DraftComponent[] = [
  { charge_code: "OFT", charge_name: "Ocean Freight", category: "FREIGHT", calc_basis: "PER_CONTAINER", unit_rate: "", min_amount: "0.00", currency_code: "USD", tax_rate_percent: "0.000", is_estimated: false },
  { charge_code: "OTHC", charge_name: "Origin THC", category: "ORIGIN", calc_basis: "PER_CONTAINER", unit_rate: "", min_amount: "0.00", currency_code: "INR", tax_rate_percent: "18.000", is_estimated: false },
  { charge_code: "DOC", charge_name: "Documentation Fee", category: "DOCUMENTATION", calc_basis: "PER_SHIPMENT", unit_rate: "", min_amount: "0.00", currency_code: "INR", tax_rate_percent: "18.000", is_estimated: false },
  { charge_code: "CUS", charge_name: "Export Customs Clearance", category: "CUSTOMS", calc_basis: "PER_SHIPMENT", unit_rate: "", min_amount: "0.00", currency_code: "INR", tax_rate_percent: "18.000", is_estimated: false },
];

export const RateManagementPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);

  const [rateCode, setRateCode] = useState("");
  const [sourceName, setSourceName] = useState("");
  const [originPortId, setOriginPortId] = useState("");
  const [destPortId, setDestPortId] = useState("");
  const [shipmentType, setShipmentType] = useState("FCL");
  const [containerType, setContainerType] = useState("20GP");
  const [customerId, setCustomerId] = useState("");
  const todayStr = new Date().toISOString().slice(0, 10);
  const plus30Str = new Date(Date.now() + 30 * 86400000).toISOString().slice(0, 10);
  const [validFrom, setValidFrom] = useState(todayStr);
  const [validTo, setValidTo] = useState(plus30Str);
  const [rateComponents, setRateComponents] = useState<DraftComponent[]>(DEFAULT_RATE_COMPONENTS);
  const [rateSearch, setRateSearch] = useState("");

  // FX Form
  const [fxBase, setFxBase] = useState("USD");
  const [fxQuote, setFxQuote] = useState("INR");
  const [fxRate, setFxRate] = useState("");
  const [fxSource, setFxSource] = useState("");
  const [fxValidFrom, setFxValidFrom] = useState(todayStr);
  const [fxValidTo, setFxValidTo] = useState(plus30Str);

  // Port Form
  const [unlocode, setUnlocode] = useState("");
  const [portName, setPortName] = useState("");
  const [portCity, setPortCity] = useState("");
  const [portCountry, setPortCountry] = useState("IN");

  // Carrier Form
  const [carrierName, setCarrierName] = useState("");
  const [scacCode, setScacCode] = useState("");
  const [carrierType, setCarrierType] = useState("SEA_LINE");
  const [carrierWebsite, setCarrierWebsite] = useState("");

  // HS Code Form
  const [hsCode, setHsCode] = useState("");
  const [hsChapter, setHsChapter] = useState("");
  const [hsDescription, setHsDescription] = useState("");
  const [hsGstRate, setHsGstRate] = useState("");
  const [hsRequiresLicense, setHsRequiresLicense] = useState(false);

  const { data: rates = [] } = useQuery({
    queryKey: ["rates"],
    queryFn: async () => (await apiClient.get<RateCard[]>("/rates?active_only=false")).data,
  });
  const { data: ports = [] } = useQuery({
    queryKey: ["ports"],
    queryFn: async () => (await apiClient.get<Port[]>("/master/ports")).data,
  });
  const { data: fxRates = [] } = useQuery({
    queryKey: ["exchange-rates"],
    queryFn: async () => (await apiClient.get("/master/exchange-rates")).data,
  });
  const { data: carriers = [] } = useQuery({
    queryKey: ["carriers"],
    queryFn: async () => (await apiClient.get<Carrier[]>("/master/carriers")).data,
  });
  const { data: hsCodes = [] } = useQuery({
    queryKey: ["hs-codes"],
    queryFn: async () => (await apiClient.get("/master/hs-codes")).data,
  });
  const { data: customers = [] } = useQuery({
    queryKey: ["customers"],
    queryFn: async () => (await apiClient.get<Customer[]>("/customers")).data,
    enabled: hasPermission("customers:read"),
  });

  const createRate = useMutation({
    mutationFn: async () => {
      const components = rateComponents
        .filter((c) => c.charge_code.trim() && c.unit_rate.trim())
        .map((c) => ({
          ...c,
          charge_code: c.charge_code.trim().toUpperCase(),
          unit_rate: c.unit_rate.trim(),
          min_amount: c.min_amount.trim() || "0.00",
          tax_rate_percent: c.tax_rate_percent.trim() || "0.000",
        }));
      return apiClient.post("/rates", {
        rate_code: rateCode,
        source_type: customerId ? "CUSTOMER_CONTRACT" : "CARRIER",
        source_name: sourceName,
        customer_id: customerId || null,
        origin_port_id: originPortId || null,
        destination_port_id: destPortId || null,
        shipment_type: shipmentType,
        container_type: shipmentType === "FCL" ? containerType : null,
        currency_code: "USD",
        valid_from: validFrom,
        valid_to: validTo,
        components,
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["rates"] });
      setRateCode("");
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const createFx = useMutation({
    mutationFn: async () =>
      apiClient.post("/master/exchange-rates", {
        base_currency: fxBase,
        quote_currency: fxQuote,
        rate: fxRate,
        source: fxSource,
        valid_from: fxValidFrom,
        valid_to: fxValidTo,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["exchange-rates"] });
      setFxRate("");
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const createPort = useMutation({
    mutationFn: async () =>
      apiClient.post("/master/ports", {
        unlocode,
        name: portName,
        city: portCity,
        country_code: portCountry,
        port_type: "SEA",
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["ports"] });
      setUnlocode("");
      setPortName("");
      setPortCity("");
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const createCarrier = useMutation({
    mutationFn: async () =>
      apiClient.post("/master/carriers", {
        name: carrierName,
        scac_code: scacCode || undefined,
        carrier_type: carrierType,
        website: carrierWebsite || undefined,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["carriers"] });
      setCarrierName("");
      setScacCode("");
      setCarrierWebsite("");
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const createHsCode = useMutation({
    mutationFn: async () =>
      apiClient.post("/master/hs-codes", {
        code: hsCode,
        chapter: hsChapter,
        description: hsDescription,
        gst_rate_percent: hsGstRate || undefined,
        requires_license: hsRequiresLicense,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["hs-codes"] });
      setHsCode("");
      setHsChapter("");
      setHsDescription("");
      setHsGstRate("");
      setHsRequiresLicense(false);
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  return (
    <div>
      <PageHeader
        title="Rate Cards, Ports & FX Management"
        subtitle="All rates require explicit source attribution, currency, and validity dates; zero hardcoded tariffs"
      />
      <ErrorBanner message={error} />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
        {hasPermission("master:write") && (
          <>
            <div className="erp-card p-4">
              <h2 className="text-xs font-semibold uppercase text-slate-600 mb-3">Configure Port (POL / POD)</h2>
              <div className="grid grid-cols-2 gap-2.5">
                <input className="erp-input" placeholder="UN/LOCODE (e.g. INHZR)" value={unlocode} onChange={(e) => setUnlocode(e.target.value)} />
                <input className="erp-input" placeholder="Port Name" value={portName} onChange={(e) => setPortName(e.target.value)} />
                <input className="erp-input" placeholder="City" value={portCity} onChange={(e) => setPortCity(e.target.value)} />
                <input className="erp-input" placeholder="Country (IN/AE)" value={portCountry} onChange={(e) => setPortCountry(e.target.value)} />
              </div>
              <button onClick={() => createPort.mutate()} className="erp-btn-secondary mt-3">Add Port</button>
            </div>

            <div className="erp-card p-4">
              <h2 className="text-xs font-semibold uppercase text-slate-600 mb-3">Add Verified Exchange Rate</h2>
              <div className="grid grid-cols-2 gap-2.5">
                <input className="erp-input" placeholder="Base (USD)" value={fxBase} onChange={(e) => setFxBase(e.target.value)} />
                <input className="erp-input" placeholder="Quote (INR)" value={fxQuote} onChange={(e) => setFxQuote(e.target.value)} />
                <input className="erp-input" placeholder="Rate (e.g. 84.50)" value={fxRate} onChange={(e) => setFxRate(e.target.value)} />
                <input className="erp-input" placeholder="Source (e.g. RBI/Bank)" value={fxSource} onChange={(e) => setFxSource(e.target.value)} />
                <input className="erp-input" type="date" value={fxValidFrom} onChange={(e) => setFxValidFrom(e.target.value)} />
                <input className="erp-input" type="date" value={fxValidTo} onChange={(e) => setFxValidTo(e.target.value)} />
              </div>
              <button onClick={() => createFx.mutate()} disabled={!fxRate || !fxSource} className="erp-btn-secondary mt-3">Save Exchange Rate</button>
            </div>

            <div className="erp-card p-4">
              <h2 className="text-xs font-semibold uppercase text-slate-600 mb-3">Configure Shipping Line / Carrier</h2>
              <div className="grid grid-cols-2 gap-2.5">
                <input className="erp-input" placeholder="Carrier Name *" value={carrierName} onChange={(e) => setCarrierName(e.target.value)} />
                <input className="erp-input" placeholder="SCAC Code (e.g. MAEU)" value={scacCode} onChange={(e) => setScacCode(e.target.value)} />
                <select className="erp-input" value={carrierType} onChange={(e) => setCarrierType(e.target.value)}>
                  <option value="SEA_LINE">SEA_LINE</option>
                  <option value="NVOCC">NVOCC</option>
                  <option value="AIRLINE">AIRLINE</option>
                </select>
                <input className="erp-input" placeholder="Carrier Website (optional)" value={carrierWebsite} onChange={(e) => setCarrierWebsite(e.target.value)} />
              </div>
              <button onClick={() => createCarrier.mutate()} disabled={!carrierName} className="erp-btn-secondary mt-3">Add Carrier</button>
            </div>

            <div className="erp-card p-4">
              <h2 className="text-xs font-semibold uppercase text-slate-600 mb-3">Configure HS Code (ITC-HS)</h2>
              <div className="grid grid-cols-2 gap-2.5">
                <input className="erp-input" placeholder="HS Code * (e.g. 54075290)" value={hsCode} onChange={(e) => setHsCode(e.target.value)} />
                <input className="erp-input" placeholder="Chapter * (e.g. 54)" value={hsChapter} onChange={(e) => setHsChapter(e.target.value)} />
                <input className="erp-input col-span-2" placeholder="Goods Description *" value={hsDescription} onChange={(e) => setHsDescription(e.target.value)} />
                <input className="erp-input" placeholder="GST % (optional)" value={hsGstRate} onChange={(e) => setHsGstRate(e.target.value)} />
                <label className="flex items-center gap-2 text-xs text-slate-700 px-2">
                  <input type="checkbox" checked={hsRequiresLicense} onChange={(e) => setHsRequiresLicense(e.target.checked)} />
                  Requires DGFT License
                </label>
              </div>
              <button onClick={() => createHsCode.mutate()} disabled={!hsCode || !hsChapter || !hsDescription} className="erp-btn-secondary mt-3">Add HS Code</button>
            </div>
          </>
        )}
      </div>

      {hasPermission("rates:write") && (
        <div className="erp-card p-4 mb-6">
          <h2 className="text-xs font-semibold uppercase text-slate-600 mb-3">Create Multi-Component Rate Card (FCL / LCL / Contract)</h2>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3 mb-4">
            <input className="erp-input" placeholder="Rate Code *" value={rateCode} onChange={(e) => setRateCode(e.target.value)} />
            <input className="erp-input" placeholder="Carrier / Vendor Source *" value={sourceName} onChange={(e) => setSourceName(e.target.value)} />
            <select className="erp-input" value={originPortId} onChange={(e) => setOriginPortId(e.target.value)}>
              <option value="">Origin Port *</option>
              {ports.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.unlocode})</option>)}
            </select>
            <select className="erp-input" value={destPortId} onChange={(e) => setDestPortId(e.target.value)}>
              <option value="">Destination Port *</option>
              {ports.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.unlocode})</option>)}
            </select>
            <select className="erp-input" value={shipmentType} onChange={(e) => setShipmentType(e.target.value)}>
              <option value="FCL">FCL</option>
              <option value="LCL">LCL</option>
            </select>
            <input className="erp-input" placeholder="Container (20GP/40HC)" disabled={shipmentType !== "FCL"} value={containerType} onChange={(e) => setContainerType(e.target.value)} />
            <input className="erp-input" type="date" value={validFrom} onChange={(e) => setValidFrom(e.target.value)} />
            <input className="erp-input" type="date" placeholder="Valid To" value={validTo} onChange={(e) => setValidTo(e.target.value)} />
            <select className="erp-input md:col-span-2" value={customerId} onChange={(e) => setCustomerId(e.target.value)}>
              <option value="">General Tariff (or Pick Specific Customer Contract)</option>
              {customers.map((c) => <option key={c.id} value={c.id}>{c.customer_code} - {c.legal_name}</option>)}
            </select>
          </div>

          <div className="space-y-2 mb-3">
            {rateComponents.map((row, idx) => (
              <div key={idx} className="grid grid-cols-2 md:grid-cols-9 gap-2 items-center border border-slate-200 rounded p-2 text-xs">
                <input
                  className="erp-input"
                  placeholder="Code"
                  value={row.charge_code}
                  onChange={(e) =>
                    setRateComponents((prev) => prev.map((r, i) => (i === idx ? { ...r, charge_code: e.target.value } : r)))
                  }
                />
                <input
                  className="erp-input md:col-span-2"
                  placeholder="Charge Name"
                  value={row.charge_name}
                  onChange={(e) =>
                    setRateComponents((prev) => prev.map((r, i) => (i === idx ? { ...r, charge_name: e.target.value } : r)))
                  }
                />
                <select
                  className="erp-input"
                  value={row.category}
                  onChange={(e) =>
                    setRateComponents((prev) => prev.map((r, i) => (i === idx ? { ...r, category: e.target.value } : r)))
                  }
                >
                  {["FREIGHT", "ORIGIN", "DESTINATION", "CUSTOMS", "DOCUMENTATION", "INLAND", "SURCHARGE", "PORT"].map((cat) => (
                    <option key={cat} value={cat}>{cat}</option>
                  ))}
                </select>
                <select
                  className="erp-input"
                  value={row.calc_basis}
                  onChange={(e) =>
                    setRateComponents((prev) => prev.map((r, i) => (i === idx ? { ...r, calc_basis: e.target.value } : r)))
                  }
                >
                  {["PER_CONTAINER", "PER_SHIPMENT", "PER_CBM", "PER_KG", "PERCENTAGE"].map((b) => (
                    <option key={b} value={b}>{b}</option>
                  ))}
                </select>
                <input
                  className="erp-input"
                  placeholder="Unit Rate *"
                  value={row.unit_rate}
                  onChange={(e) =>
                    setRateComponents((prev) => prev.map((r, i) => (i === idx ? { ...r, unit_rate: e.target.value } : r)))
                  }
                />
                <select
                  className="erp-input"
                  value={row.currency_code}
                  onChange={(e) =>
                    setRateComponents((prev) => prev.map((r, i) => (i === idx ? { ...r, currency_code: e.target.value } : r)))
                  }
                >
                  <option value="USD">USD</option>
                  <option value="INR">INR</option>
                  <option value="AED">AED</option>
                </select>
                <input
                  className="erp-input"
                  placeholder="GST %"
                  value={row.tax_rate_percent}
                  onChange={(e) =>
                    setRateComponents((prev) => prev.map((r, i) => (i === idx ? { ...r, tax_rate_percent: e.target.value } : r)))
                  }
                />
                <div className="flex items-center gap-1.5">
                  <label className="flex items-center gap-1 text-[11px]">
                    <input
                      type="checkbox"
                      checked={row.is_estimated}
                      onChange={(e) =>
                        setRateComponents((prev) => prev.map((r, i) => (i === idx ? { ...r, is_estimated: e.target.checked } : r)))
                      }
                    />
                    Est
                  </label>
                  {rateComponents.length > 1 && (
                    <button
                      type="button"
                      onClick={() => setRateComponents((prev) => prev.filter((_, i) => i !== idx))}
                      className="text-rose-600 underline text-[11px]"
                    >
                      Del
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() =>
                setRateComponents((prev) => [
                  ...prev,
                  {
                    charge_code: "DTHC",
                    charge_name: "Destination Charge",
                    category: "DESTINATION",
                    calc_basis: shipmentType === "LCL" ? "PER_CBM" : "PER_CONTAINER",
                    unit_rate: "",
                    min_amount: "0.00",
                    currency_code: "AED",
                    tax_rate_percent: "0.000",
                    is_estimated: false,
                  },
                ])
              }
              className="erp-btn-secondary"
            >
              + Add Charge Row
            </button>
            <button onClick={() => createRate.mutate()} disabled={!rateCode || !sourceName || !validTo} className="erp-btn-primary">
              Save Rate Card
            </button>
          </div>
        </div>
      )}

      <div className="erp-card overflow-x-auto mb-6">
        <FilterToolbar
          search={rateSearch}
          onSearchChange={setRateSearch}
          placeholder="Search rate code or source..."
          onExportCsv={() =>
            exportRowsToCsv(
              "rate_cards.csv",
              ["Rate Code", "Source", "Type", "Equipment", "Valid From", "Valid To"],
              rates.map((r) => [r.rate_code, r.source_name, r.source_type, `${r.shipment_type}/${r.container_type || "ALL"}`, r.valid_from, r.valid_to])
            )
          }
        />
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase">
            <tr>
              <th className="px-4 py-2.5">Rate Code</th>
              <th className="px-4 py-2.5">Source</th>
              <th className="px-4 py-2.5">Equipment</th>
              <th className="px-4 py-2.5">Validity</th>
              <th className="px-4 py-2.5">Components</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rates
              .filter(
                (r) =>
                  !rateSearch ||
                  r.rate_code.toLowerCase().includes(rateSearch.toLowerCase()) ||
                  r.source_name.toLowerCase().includes(rateSearch.toLowerCase())
              )
              .map((r) => (
              <tr key={r.id}>
                <td className="px-4 py-3 font-mono font-medium">
                  {r.rate_code} {r.is_test_data && <StatusBadge value="DEV_TEST_DATA" />}
                </td>
                <td className="px-4 py-3">{r.source_name}</td>
                <td className="px-4 py-3 font-mono">{r.shipment_type} / {r.container_type || "ALL"}</td>
                <td className="px-4 py-3 font-mono">{r.valid_from} → {r.valid_to}</td>
                <td className="px-4 py-3 space-y-0.5">
                  {r.components.map((c) => (
                    <div key={c.id} className="font-mono text-[11px]">
                      {c.charge_code}: {c.unit_rate} {c.currency_code} ({c.calc_basis})
                    </div>
                  ))}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="erp-card p-4 mb-6">
        <h2 className="text-xs font-semibold uppercase text-slate-600 mb-2">Active Exchange Rates</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-2 text-xs">
          {fxRates.map((fx: any) => (
            <div key={fx.id} className="border border-slate-200 rounded p-2.5 font-mono">
              {fx.base_currency}/{fx.quote_currency} = <strong>{fx.rate}</strong>
              <div className="text-[11px] text-slate-500">{fx.source} ({fx.valid_from}..{fx.valid_to})</div>
            </div>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="erp-card p-4">
          <h2 className="text-xs font-semibold uppercase text-slate-600 mb-2">Configured Carriers ({carriers.length})</h2>
          {carriers.length === 0 ? (
            <p className="text-xs text-slate-500">No carriers configured.</p>
          ) : (
            <div className="space-y-1.5 text-xs">
              {carriers.map((c) => (
                <div key={c.id} className="flex items-center justify-between border border-slate-200 rounded px-3 py-2">
                  <div>
                    <span className="font-medium">{c.name}</span>{" "}
                    {c.scac_code && <span className="font-mono text-slate-500">({c.scac_code})</span>}
                  </div>
                  <StatusBadge value={c.api_integration_status} />
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="erp-card p-4">
          <h2 className="text-xs font-semibold uppercase text-slate-600 mb-2">Configured HS Codes ({hsCodes.length})</h2>
          {hsCodes.length === 0 ? (
            <p className="text-xs text-slate-500">No HS codes configured.</p>
          ) : (
            <div className="space-y-1.5 text-xs">
              {hsCodes.map((h: any) => (
                <div key={h.id} className="flex items-center justify-between border border-slate-200 rounded px-3 py-2">
                  <div>
                    <span className="font-mono font-medium">{h.code}</span>{" "}
                    <span className="text-slate-600">Ch.{h.chapter} — {h.description}</span>
                  </div>
                  {h.requires_license && <StatusBadge value="PENDING" />}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
