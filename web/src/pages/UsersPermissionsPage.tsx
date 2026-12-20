import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient, extractApiError } from "../api/client";
import type { Customer } from "../api/types";
import { ErrorBanner, PageHeader, StatusBadge } from "../components/ui";
import { useAuth } from "../auth/AuthContext";

export const UsersPermissionsPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [roleCode, setRoleCode] = useState("SALES_EXEC");
  const [customerId, setCustomerId] = useState("");

  const { data: users = [] } = useQuery({
    queryKey: ["users"],
    queryFn: async () => (await apiClient.get("/users")).data,
  });
  const { data: roles = [] } = useQuery({
    queryKey: ["roles"],
    queryFn: async () => (await apiClient.get("/users/roles")).data,
  });
  const { data: permissions = [] } = useQuery({
    queryKey: ["permissions"],
    queryFn: async () => (await apiClient.get("/users/permissions")).data,
  });
  const { data: customers = [] } = useQuery({
    queryKey: ["customers"],
    queryFn: async () => (await apiClient.get<Customer[]>("/customers")).data,
    enabled: hasPermission("customers:read"),
  });

  const createUser = useMutation({
    mutationFn: async () =>
      apiClient.post("/users", {
        email,
        full_name: fullName,
        password,
        role_codes: [roleCode],
        customer_id: roleCode === "CUSTOMER" ? customerId || null : null,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["users"] });
      setEmail("");
      setFullName("");
      setPassword("");
      setCustomerId("");
      setError(null);
    },
    onError: (e) => setError(extractApiError(e)),
  });

  const toggleActive = useMutation({
    mutationFn: async ({ id, is_active }: { id: string; is_active: boolean }) =>
      apiClient.patch(`/users/${id}`, { is_active }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }),
    onError: (e) => setError(extractApiError(e)),
  });

  return (
    <div>
      <PageHeader title="Users & RBAC Permissions" subtitle="Server-enforced role assignments across 8 operational, financial, customs, and customer roles" />
      <ErrorBanner message={error} />

      {hasPermission("users:write") && (
        <div className="erp-card p-4 mb-6">
          <h2 className="text-xs font-semibold uppercase text-slate-600 mb-3">Create Staff or Customer Account</h2>
          <div className="grid grid-cols-1 md:grid-cols-6 gap-3">
            <input className="erp-input" type="email" placeholder="Email *" value={email} onChange={(e) => setEmail(e.target.value)} />
            <input className="erp-input" placeholder="Full Name *" value={fullName} onChange={(e) => setFullName(e.target.value)} />
            <input className="erp-input" type="password" placeholder="Password (min 10 chars)" value={password} onChange={(e) => setPassword(e.target.value)} />
            <select className="erp-input" value={roleCode} onChange={(e) => setRoleCode(e.target.value)}>
              {roles.map((r: any) => (
                <option key={r.code} value={r.code}>{r.name}</option>
              ))}
            </select>
            {roleCode === "CUSTOMER" && (
              <select className="erp-input" value={customerId} onChange={(e) => setCustomerId(e.target.value)}>
                <option value="">Bind Customer *</option>
                {customers.map((c) => (
                  <option key={c.id} value={c.id}>{c.customer_code} - {c.legal_name}</option>
                ))}
              </select>
            )}
            <button
              onClick={() => createUser.mutate()}
              disabled={!email || !fullName || password.length < 10 || (roleCode === "CUSTOMER" && !customerId)}
              className="erp-btn-primary"
            >
              Create User
            </button>
          </div>
        </div>
      )}

      <div className="erp-card overflow-x-auto mb-6">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase">
            <tr>
              <th className="px-4 py-2.5">Full Name</th>
              <th className="px-4 py-2.5">Email</th>
              <th className="px-4 py-2.5">Roles</th>
              <th className="px-4 py-2.5">Status</th>
              <th className="px-4 py-2.5">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {users.map((u: any) => (
              <tr key={u.id}>
                <td className="px-4 py-3 font-medium">{u.full_name}</td>
                <td className="px-4 py-3 font-mono">{u.email}</td>
                <td className="px-4 py-3">
                  {u.roles.join(", ")}
                  {u.customer_id && <span className="ml-1 font-mono text-[10px] text-slate-500">({u.customer_id.slice(0, 8)})</span>}
                </td>
                <td className="px-4 py-3"><StatusBadge value={u.is_active ? "APPROVED" : "REJECTED"} /></td>
                <td className="px-4 py-3">
                  {hasPermission("users:write") && (
                    <button
                      onClick={() => toggleActive.mutate({ id: u.id, is_active: !u.is_active })}
                      className="erp-btn-secondary py-1 px-2"
                    >
                      {u.is_active ? "Deactivate" : "Activate"}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="erp-card overflow-x-auto">
        <h2 className="px-4 py-3 text-xs font-semibold uppercase text-slate-600 border-b border-slate-200">
          Backend RBAC Permission Matrix ({permissions.length} permissions)
        </h2>
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase">
            <tr>
              <th className="px-4 py-2">Module</th>
              <th className="px-4 py-2">Permission Code</th>
              <th className="px-4 py-2">Description</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {permissions.map((p: any) => (
              <tr key={p.id}>
                <td className="px-4 py-2 font-medium text-slate-700">{p.module}</td>
                <td className="px-4 py-2 font-mono">{p.code}</td>
                <td className="px-4 py-2 text-slate-600">{p.description || "-"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
