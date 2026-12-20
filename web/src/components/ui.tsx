import React from "react";

const TONE_MAP: Record<string, string> = {
  VERIFIED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  COMPLETE_VERIFIED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  APPROVED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  APPROVED_INTERNAL: "bg-emerald-50 text-emerald-700 border-emerald-200",
  ACCEPTED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  OFFICIALLY_ISSUED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  ISSUED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  PAID: "bg-emerald-50 text-emerald-700 border-emerald-200",
  PASSED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  CLEARED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  DELIVERED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  INCLUDED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  CONTAINS_ESTIMATES: "bg-amber-50 text-amber-800 border-amber-200",
  ESTIMATED: "bg-amber-50 text-amber-800 border-amber-200",
  PENDING: "bg-amber-50 text-amber-800 border-amber-200",
  PENDING_APPROVAL: "bg-amber-50 text-amber-800 border-amber-200",
  UNDER_REVIEW: "bg-amber-50 text-amber-800 border-amber-200",
  PENDING_VERIFICATION: "bg-amber-50 text-amber-800 border-amber-200",
  REVIEW_REQUIRED: "bg-amber-50 text-amber-800 border-amber-200",
  PARTIALLY_PAID: "bg-amber-50 text-amber-800 border-amber-200",
  MISSING_COMPONENTS: "bg-rose-50 text-rose-700 border-rose-200",
  REJECTED: "bg-rose-50 text-rose-700 border-rose-200",
  EXPIRED: "bg-rose-50 text-rose-700 border-rose-200",
  FAILED: "bg-rose-50 text-rose-700 border-rose-200",
  HOLD: "bg-rose-50 text-rose-700 border-rose-200",
  UNVERIFIED: "bg-rose-50 text-rose-700 border-rose-200",
};

export const StatusBadge: React.FC<{ value: string }> = ({ value }) => {
  const cls = TONE_MAP[value] || "bg-slate-100 text-slate-700 border-slate-200";
  return (
    <span className={`inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-medium ${cls}`}>
      {value.replace(/_/g, " ")}
    </span>
  );
};

export const PageHeader: React.FC<{
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
}> = ({ title, subtitle, actions }) => (
  <div className="mb-5 flex flex-wrap items-start justify-between gap-3 border-b border-slate-200 pb-4">
    <div>
      <h1 className="text-lg font-semibold text-slate-900 tracking-tight">{title}</h1>
      {subtitle && <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p>}
    </div>
    {actions && <div className="flex items-center gap-2">{actions}</div>}
  </div>
);

export const ErrorBanner: React.FC<{ message: string | null }> = ({ message }) => {
  if (!message) return null;
  return (
    <div className="mb-4 rounded border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-800">
      <span className="font-semibold">Error: </span>
      {message}
    </div>
  );
};

export const FilterToolbar: React.FC<{
  search: string;
  onSearchChange: (val: string) => void;
  placeholder?: string;
  statusFilter?: string;
  onStatusFilterChange?: (val: string) => void;
  statuses?: string[];
  onExportCsv?: () => void;
  exportLabel?: string;
}> = ({
  search,
  onSearchChange,
  placeholder = "Search records...",
  statusFilter,
  onStatusFilterChange,
  statuses,
  onExportCsv,
  exportLabel = "Export CSV",
}) => (
  <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 bg-slate-50 border-b border-slate-200">
    <div className="flex flex-wrap items-center gap-2 flex-1 min-w-[220px]">
      <input
        className="erp-input max-w-xs"
        placeholder={placeholder}
        value={search}
        onChange={(e) => onSearchChange(e.target.value)}
      />
      {statuses && onStatusFilterChange && (
        <select
          className="erp-input max-w-[180px]"
          value={statusFilter || ""}
          onChange={(e) => onStatusFilterChange(e.target.value)}
        >
          <option value="">All Statuses</option>
          {statuses.map((st) => (
            <option key={st} value={st}>
              {st.replace(/_/g, " ")}
            </option>
          ))}
        </select>
      )}
    </div>
    {onExportCsv && (
      <button type="button" onClick={onExportCsv} className="erp-btn-secondary py-1 px-2.5 text-xs">
        {exportLabel}
      </button>
    )}
  </div>
);
