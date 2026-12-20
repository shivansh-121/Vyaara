import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "../api/client";
import { PageHeader } from "../components/ui";

export const AuditLogsPage: React.FC = () => {
  const [entityFilter, setEntityFilter] = useState("");
  const { data: logs = [] } = useQuery({
    queryKey: ["audit-logs", entityFilter],
    queryFn: async () => {
      const q = entityFilter ? `?entity_type=${encodeURIComponent(entityFilter)}` : "";
      return (await apiClient.get(`/audit-logs${q}`)).data;
    },
  });

  return (
    <div>
      <PageHeader
        title="Immutable Audit Trail"
        subtitle="Chronological log of authentication events, pricing snapshots, approvals, documents, customs, and financial mutations"
        actions={
          <input
            className="erp-input w-48"
            placeholder="Filter entity (e.g. quotation)"
            value={entityFilter}
            onChange={(e) => setEntityFilter(e.target.value)}
          />
        }
      />
      <div className="erp-card overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase">
            <tr>
              <th className="px-4 py-2.5">Timestamp</th>
              <th className="px-4 py-2.5">Actor Role</th>
              <th className="px-4 py-2.5">Action</th>
              <th className="px-4 py-2.5">Entity</th>
              <th className="px-4 py-2.5">Details</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {logs.map((l: any) => (
              <tr key={l.id}>
                <td className="px-4 py-2.5 font-mono text-[11px]">{new Date(l.created_at).toLocaleString()}</td>
                <td className="px-4 py-2.5">{l.actor_role || "SYSTEM"}</td>
                <td className="px-4 py-2.5 font-mono font-semibold">{l.action}</td>
                <td className="px-4 py-2.5 font-mono">{l.entity_type}:{l.entity_id.slice(0, 8)}</td>
                <td className="px-4 py-2.5 font-mono text-[11px] max-w-md truncate">
                  {JSON.stringify(l.after_state || l.before_state || {})}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
