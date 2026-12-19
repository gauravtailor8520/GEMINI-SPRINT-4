import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiFetch, getStoredToken, registerUnauthorizedHandler, setStoredToken } from "../lib/apiClient";
import type { AuthUser, Organization } from "../types/api";

interface AuthContextValue {
  user: AuthUser | null;
  organization: Organization | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  hasPermission: (permission: string) => boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (payload: {
    email: string;
    full_name: string;
    password: string;
    organization_name: string;
    currency: string;
  }) => Promise<void>;
  logout: () => void;
  refreshProfile: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [organization, setOrganization] = useState<Organization | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(Boolean(getStoredToken()));

  const logout = useCallback(() => {
    setStoredToken(null);
    setUser(null);
    setOrganization(null);
  }, []);

  const refreshProfile = useCallback(async () => {
    const token = getStoredToken();
    if (!token) {
      setIsLoading(false);
      return;
    }
    setIsLoading(true);
    try {
      const [me, org] = await Promise.all([
        apiFetch<AuthUser>("/api/v1/auth/me"),
        apiFetch<Organization>("/api/v1/organizations"),
      ]);
      setUser(me);
      setOrganization(org);
    } catch {
      logout();
    } finally {
      setIsLoading(false);
    }
  }, [logout]);

  useEffect(() => {
    registerUnauthorizedHandler(logout);
    void refreshProfile();
    return () => registerUnauthorizedHandler(null);
  }, [logout, refreshProfile]);

  const login = async (email: string, password: string) => {
    const res = await apiFetch<{ access_token: string }>("/api/v1/auth/login", {
      method: "POST",
      skipAuth: true,
      body: JSON.stringify({ email, password }),
    });
    setStoredToken(res.access_token);
    await refreshProfile();
  };

  const register = async (payload: {
    email: string;
    full_name: string;
    password: string;
    organization_name: string;
    currency: string;
  }) => {
    const res = await apiFetch<{ access_token: string }>("/api/v1/auth/register", {
      method: "POST",
      skipAuth: true,
      body: JSON.stringify(payload),
    });
    setStoredToken(res.access_token);
    await refreshProfile();
  };

  const hasPermission = useCallback(
    (permission: string) => {
      if (!user) return false;
      return user.permissions.includes(permission);
    },
    [user],
  );

  return (
    <AuthContext.Provider
      value={{
        user,
        organization,
        isLoading,
        isAuthenticated: Boolean(user),
        hasPermission,
        login,
        register,
        logout,
        refreshProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
