# FinPilot AI — Frontend Architecture

## 1. Stack
- **Build & Runtime:** Vite + React 18 + TypeScript (strict mode)
- **Styling:** Tailwind CSS v3 + CSS theme tokens (Light & Dark themes)
- **Routing:** `react-router-dom` v6 with `ProtectedRoute` + permission-aware sidebar filtering
- **Server State:** `@tanstack/react-query` (caching, invalidation, retries, cancellation)
- **Charts:** `recharts` (responsive bar, line, area, pie charts)
- **Forms & Validation:** `react-hook-form` + `@hookform/resolvers` + `zod`
- **Icons:** `lucide-react`
- **Testing:** `vitest` + `@testing-library/react` + `@testing-library/jest-dom`

## 2. State Separation
- **Auth & Org Context (`src/context/AuthContext.tsx`):** JWT token, verified `/api/v1/auth/me` principal, `organization_id`, `role`, `permissions`, login/logout/session expiry handler. (Never stores raw financial ledgers in `localStorage`.)
- **Theme & UI Context (`src/context/ThemeContext.tsx`):** Light/dark theme preference, mobile sidebar state.
- **Server State (TanStack Query):** All financial KPIs, transactions, documents, investigations, workflows, approvals, agents, and reports.
- **Chat State (`src/pages/CopilotPage.tsx`):** Multi-turn `conversation_id`, streaming state, structured response cards, copy/export helpers.
