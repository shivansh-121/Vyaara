import React, { Component, Suspense, lazy } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "./auth/AuthContext";
import { AppShell } from "./components/AppShell";
const AuditLogsPage = lazy(() => import("./pages/AuditLogsPage").then((module) => ({ default: module.AuditLogsPage })));
const CustomersPage = lazy(() =>
  import("./pages/CustomersPage").then((module) => ({ default: module.CustomersPage }))
);
const CustomsPage = lazy(() => import("./pages/CustomsPage").then((module) => ({ default: module.CustomsPage })));
const DashboardPage = lazy(() => import("./pages/DashboardPage").then((module) => ({ default: module.DashboardPage })));
const DocumentsPage = lazy(() => import("./pages/DocumentsPage").then((module) => ({ default: module.DocumentsPage })));
const EnquiriesPage = lazy(() => import("./pages/EnquiriesPage").then((module) => ({ default: module.EnquiriesPage })));
const FinancePage = lazy(() => import("./pages/FinancePage").then((module) => ({ default: module.FinancePage })));
const LoginPage = lazy(() => import("./pages/LoginPage").then((module) => ({ default: module.LoginPage })));
const QuotationsPage = lazy(() => import("./pages/QuotationsPage").then((module) => ({ default: module.QuotationsPage })));
const RateManagementPage = lazy(() =>
  import("./pages/RateManagementPage").then((module) => ({ default: module.RateManagementPage }))
);
const ReportsPage = lazy(() => import("./pages/ReportsPage").then((module) => ({ default: module.ReportsPage })));
const ShipmentDetailsPage = lazy(() =>
  import("./pages/ShipmentDetailsPage").then((module) => ({ default: module.ShipmentDetailsPage }))
);
const ShipmentsPage = lazy(() => import("./pages/ShipmentsPage").then((module) => ({ default: module.ShipmentsPage })));
const SystemSettingsPage = lazy(() =>
  import("./pages/SystemSettingsPage").then((module) => ({ default: module.SystemSettingsPage }))
);
const UsersPermissionsPage = lazy(() =>
  import("./pages/UsersPermissionsPage").then((module) => ({ default: module.UsersPermissionsPage }))
);
const VendorsPage = lazy(() => import("./pages/VendorsPage").then((module) => ({ default: module.VendorsPage })));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 15000,
    },
  },
});

const ProtectedRoute: React.FC<{ children: React.ReactNode; permission?: string }> = ({ children, permission }) => {
  const { user, loading, hasPermission } = useAuth();
  if (loading) return <div className="p-8 text-xs text-slate-500">Verifying session...</div>;
  if (!user) return <Navigate to="/login" replace />;
  if (permission && !hasPermission(permission)) {
    return <div className="p-8 text-sm text-rose-700">You do not have permission to access this page.</div>;
  }
  return <>{children}</>;
};

class AppErrorBoundary extends Component<{ children: React.ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (this.state.failed) {
      return <div className="p-8 text-sm text-rose-700">The application encountered an unexpected error.</div>;
    }
    return this.props.children;
  }
}

export const App: React.FC = () => (
  <AppErrorBoundary>
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <Suspense fallback={<div className="p-8 text-xs text-slate-500">Loading...</div>}>
          <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route
          path="/"
          element={
            <ProtectedRoute>
              <AppShell />
            </ProtectedRoute>
          }
        >
          <Route index element={<DashboardPage />} />
          <Route path="customers" element={<ProtectedRoute permission="customers:read"><CustomersPage /></ProtectedRoute>} />
          <Route path="vendors" element={<ProtectedRoute permission="vendors:read"><VendorsPage /></ProtectedRoute>} />
          <Route path="enquiries" element={<ProtectedRoute permission="enquiries:read"><EnquiriesPage /></ProtectedRoute>} />
          <Route path="rates" element={<ProtectedRoute permission="rates:read"><RateManagementPage /></ProtectedRoute>} />
          <Route path="quotations" element={<ProtectedRoute permission="quotations:read"><QuotationsPage /></ProtectedRoute>} />
          <Route path="shipments" element={<ProtectedRoute permission="shipments:read"><ShipmentsPage /></ProtectedRoute>} />
          <Route path="shipments/:id" element={<ProtectedRoute permission="shipments:read"><ShipmentDetailsPage /></ProtectedRoute>} />
          <Route path="documents" element={<ProtectedRoute permission="documents:read"><DocumentsPage /></ProtectedRoute>} />
          <Route path="customs" element={<ProtectedRoute permission="customs:read"><CustomsPage /></ProtectedRoute>} />
          <Route path="finance" element={<ProtectedRoute permission="finance:read"><FinancePage /></ProtectedRoute>} />
          <Route path="reports" element={<ProtectedRoute permission="reports:read"><ReportsPage /></ProtectedRoute>} />
          <Route path="users" element={<ProtectedRoute permission="users:read"><UsersPermissionsPage /></ProtectedRoute>} />
          <Route path="settings" element={<ProtectedRoute permission="settings:read"><SystemSettingsPage /></ProtectedRoute>} />
          <Route path="audit-logs" element={<ProtectedRoute permission="audit:read"><AuditLogsPage /></ProtectedRoute>} />
        </Route>
          </Routes>
        </Suspense>
      </AuthProvider>
    </QueryClientProvider>
  </AppErrorBoundary>
);

export default App;
