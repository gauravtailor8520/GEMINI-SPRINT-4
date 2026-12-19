import React from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import { AppShell } from "./components/layout/AppShell";
import { LoadingState } from "./components/ui/Primitives";
import { LoginPage } from "./pages/LoginPage";
import { DashboardPage } from "./pages/DashboardPage";
import { CopilotPage } from "./pages/CopilotPage";
import { AgentsPage } from "./pages/AgentsPage";
import { InvestigationsPage } from "./pages/InvestigationsPage";
import { DocumentsPage } from "./pages/DocumentsPage";
import {
  DirectoryPage,
  ExpensesPage,
  PayablesPage,
  ReceivablesPage,
  ReconciliationPage,
  TransactionsPage,
} from "./pages/OperationsPages";
import {
  BudgetingPage,
  CashFlowPage,
  FinancialHealthPage,
  ForecastingPage,
  ProfitabilityPage,
  SimulatorPage,
} from "./pages/IntelligencePages";
import {
  AuditLogsPage,
  MonthEndClosingPage,
  RiskAlertsPage,
  TaxCompliancePage,
} from "./pages/RiskAndCompliancePages";
import {
  AIUsagePage,
  ActivityCenterPage,
  ApprovalsPage,
  IntegrationsPage,
  ReportsPage,
  SettingsPage,
  TeamPage,
  WorkflowBuilderPage,
} from "./pages/AutomationAndAdminPages";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 15_000,
    },
  },
});

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, isLoading } = useAuth();
  if (isLoading) return <LoadingState message="Verifying session..." />;
  if (!isAuthenticated) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

export function AppRoutes() {
  return (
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
        <Route path="health" element={<FinancialHealthPage />} />
        <Route path="activity" element={<ActivityCenterPage />} />
        <Route path="copilot" element={<CopilotPage />} />
        <Route path="agents" element={<AgentsPage />} />
        <Route path="investigations" element={<InvestigationsPage />} />
        <Route path="knowledge" element={<DocumentsPage />} />
        <Route path="documents" element={<DocumentsPage />} />
        <Route path="transactions" element={<TransactionsPage />} />
        <Route path="reconciliation" element={<ReconciliationPage />} />
        <Route path="payables" element={<PayablesPage />} />
        <Route path="receivables" element={<ReceivablesPage />} />
        <Route path="expenses" element={<ExpensesPage />} />
        <Route path="vendors" element={<DirectoryPage kind="vendors" />} />
        <Route path="customers" element={<DirectoryPage kind="customers" />} />
        <Route path="procurement" element={<DirectoryPage kind="procurement" />} />
        <Route path="cash-flow" element={<CashFlowPage />} />
        <Route path="forecasting" element={<ForecastingPage />} />
        <Route path="budgeting" element={<BudgetingPage />} />
        <Route path="profitability" element={<ProfitabilityPage />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route path="simulator" element={<SimulatorPage />} />
        <Route path="risk" element={<RiskAlertsPage />} />
        <Route path="fraud" element={<RiskAlertsPage title="Fraud & Anomaly Investigations" />} />
        <Route path="tax" element={<TaxCompliancePage />} />
        <Route path="audit" element={<AuditLogsPage />} />
        <Route path="month-end" element={<MonthEndClosingPage />} />
        <Route path="workflows" element={<WorkflowBuilderPage />} />
        <Route path="approvals" element={<ApprovalsPage />} />
        <Route path="scheduled" element={<WorkflowBuilderPage />} />
        <Route path="integrations" element={<IntegrationsPage />} />
        <Route path="team" element={<TeamPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="ai-usage" element={<AIUsagePage />} />
        <Route path="audit-logs" element={<AuditLogsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <BrowserRouter>
            <AppRoutes />
          </BrowserRouter>
        </AuthProvider>
      </QueryClientProvider>
    </ThemeProvider>
  );
}
