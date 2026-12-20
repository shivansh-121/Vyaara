import axios from "axios";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api/v1";

export const apiClient = axios.create({
  baseURL: API_BASE,
  timeout: 20000,
  withCredentials: true,
});

function getCookie(name: string): string | null {
  const match = document.cookie
    .split(";")
    .map((part) => part.trim())
    .find((part) => part.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.slice(name.length + 1)) : null;
}

apiClient.interceptors.request.use((config) => {
  config.headers["X-Client-Type"] = "web";
  if (config.method && ["post", "put", "patch", "delete"].includes(config.method.toLowerCase())) {
    const csrf = getCookie("vyaara_csrf_token");
    if (csrf) config.headers["X-CSRF-Token"] = csrf;
  }
  return config;
});

let refreshingPromise: Promise<string | null> | null = null;

apiClient.interceptors.response.use(
  (res) => res,
  async (error) => {
    const original = error.config;
    if (error.response?.status === 401 && !original._retry && !original.url?.includes("/auth/login")) {
      original._retry = true;
      if (!refreshingPromise) {
        const csrf = getCookie("vyaara_csrf_token");
        refreshingPromise = axios
          .post(
            `${API_BASE}/auth/refresh`,
            {},
            {
              withCredentials: true,
              headers: {
                "X-Client-Type": "web",
                ...(csrf ? { "X-CSRF-Token": csrf } : {}),
              },
            }
          )
          .then(() => "refreshed")
          .catch(() => null)
          .finally(() => {
            refreshingPromise = null;
          });
      }
      const refreshed = await refreshingPromise;
      if (refreshed) return apiClient(original);
    }
    return Promise.reject(error);
  }
);

export async function downloadAuthenticatedFile(url: string, fallbackName: string): Promise<void> {
  const resp = await apiClient.get(url, { responseType: "blob" });
  const disposition = resp.headers["content-disposition"] as string | undefined;
  const match = disposition?.match(/filename="?([^";]+)"?/i);
  const fileName = match?.[1] || fallbackName;
  const blobUrl = window.URL.createObjectURL(new Blob([resp.data]));
  const link = document.createElement("a");
  link.href = blobUrl;
  link.setAttribute("download", fileName);
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(blobUrl);
}

export function exportRowsToCsv(
  filename: string,
  headers: string[],
  rows: Array<Array<string | number | boolean | null | undefined>>
): void {
  const esc = (val: string | number | boolean | null | undefined) => {
    const s = val === null || val === undefined ? "" : String(val);
    return `"${s.replace(/"/g, '""')}"`;
  };
  const csv = [headers.map(esc).join(","), ...rows.map((r) => r.map(esc).join(","))].join("\n");
  const blobUrl = window.URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8;" }));
  const link = document.createElement("a");
  link.href = blobUrl;
  link.setAttribute("download", filename);
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(blobUrl);
}

export function extractApiError(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const detail = err.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (detail && typeof detail === "object") {
      const msg = detail.message || "Request failed";
      const missing = detail.details?.missing_components || detail.incomplete_items || detail.warnings;
      if (Array.isArray(missing) && missing.length > 0) {
        return `${msg}: ${missing.join(" | ")}`;
      }
      return msg;
    }
    return err.message;
  }
  return err instanceof Error ? err.message : "Unexpected error";
}
