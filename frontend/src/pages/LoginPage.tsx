import React, { useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { Sparkles, Lock, ShieldCheck } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { z } from "zod";
import { useAuth } from "../context/AuthContext";
import { Card } from "../components/ui/Primitives";

const loginSchema = z.object({
  email: z.string().email("Enter a valid email"),
  password: z.string().min(6, "Password must be at least 6 characters"),
});

const registerSchema = z.object({
  email: z.string().email("Enter a valid email"),
  full_name: z.string().min(2, "Full name is required"),
  password: z.string().min(8, "Password must be at least 8 characters"),
  organization_name: z.string().min(2, "Organization name is required"),
  currency: z.string().length(3, "3-letter currency code (e.g. USD, INR)"),
});

type LoginForm = z.infer<typeof loginSchema>;
type RegisterForm = z.infer<typeof registerSchema>;

export function LoginPage() {
  const { login, register: registerAccount } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loginForm = useForm<LoginForm>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });

  const regForm = useForm<RegisterForm>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      email: "",
      full_name: "",
      password: "",
      organization_name: "",
      currency: "USD",
    },
  });

  const onLogin = async (values: LoginForm) => {
    setErrorMsg(null);
    try {
      await login(values.email, values.password);
      navigate("/");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Authentication failed.");
    }
  };

  const onRegister = async (values: RegisterForm) => {
    setErrorMsg(null);
    try {
      await registerAccount(values);
      navigate("/");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Registration failed.");
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-mist px-4 py-12 dark:bg-slate-950">
      <Card className="w-full max-w-md p-6 sm:p-8">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-ink text-white dark:bg-brand">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-bold text-ink dark:text-white">FinPilot AI</h1>
            <p className="text-xs text-ink/65 dark:text-slate-400">
              Unified Financial Intelligence Platform
            </p>
          </div>
        </div>

        <div className="mt-6 flex rounded-lg border border-divider bg-mist p-1 dark:border-slate-800 dark:bg-slate-800">
          <button
            type="button"
            onClick={() => {
              setMode("login");
              setErrorMsg(null);
            }}
            className={`flex-1 rounded-md py-1.5 text-xs font-semibold transition ${
              mode === "login"
                ? "bg-canvas text-ink shadow-sm dark:bg-slate-900 dark:text-white"
                : "text-ink/65 dark:text-slate-400"
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("register");
              setErrorMsg(null);
            }}
            className={`flex-1 rounded-md py-1.5 text-xs font-semibold transition ${
              mode === "register"
                ? "bg-canvas text-ink shadow-sm dark:bg-slate-900 dark:text-white"
                : "text-ink/65 dark:text-slate-400"
            }`}
          >
            Create Organization
          </button>
        </div>

        {errorMsg && (
          <div
            role="alert"
            className="mt-4 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300"
          >
            {errorMsg}
          </div>
        )}

        {mode === "login" ? (
          <form onSubmit={loginForm.handleSubmit(onLogin)} className="mt-5 space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Work Email
              </label>
              <input
                type="email"
                {...loginForm.register("email")}
                placeholder="cfo@finpilot.demo"
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-brand focus:outline-none dark:border-slate-700 dark:bg-slate-950"
              />
              {loginForm.formState.errors.email && (
                <p className="mt-1 text-xs text-rose-600">
                  {loginForm.formState.errors.email.message}
                </p>
              )}
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Password
              </label>
              <input
                type="password"
                {...loginForm.register("password")}
                placeholder="••••••••••••"
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-brand focus:outline-none dark:border-slate-700 dark:bg-slate-950"
              />
              {loginForm.formState.errors.password && (
                <p className="mt-1 text-xs text-rose-600">
                  {loginForm.formState.errors.password.message}
                </p>
              )}
            </div>
            <button
              type="submit"
              disabled={loginForm.formState.isSubmitting}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-brand px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-hover disabled:opacity-60"
            >
              <Lock className="h-4 w-4" />
              {loginForm.formState.isSubmitting ? "Signing in..." : "Sign In"}
            </button>

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-950/60 dark:text-slate-400">
              <div className="flex items-center gap-1.5 font-semibold text-slate-700 dark:text-slate-300">
                <ShieldCheck className="h-3.5 w-3.5 text-brand" /> Demo Credentials
              </div>
              <div className="mt-1">
                CFO: <code>cfo@finpilot.demo</code> / <code>FinPilotDemo!2026</code>
              </div>
              <div>
                Viewer: <code>viewer@finpilot.demo</code> / <code>ViewerPass!2026</code>
              </div>
            </div>
          </form>
        ) : (
          <form onSubmit={regForm.handleSubmit(onRegister)} className="mt-5 space-y-3.5">
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Organization Name
              </label>
              <input
                type="text"
                {...regForm.register("organization_name")}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                  Full Name
                </label>
                <input
                  type="text"
                  {...regForm.register("full_name")}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                  Currency
                </label>
                <input
                  type="text"
                  {...regForm.register("currency")}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm uppercase dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Email
              </label>
              <input
                type="email"
                {...regForm.register("email")}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Password
              </label>
              <input
                type="password"
                {...regForm.register("password")}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <button
              type="submit"
              disabled={regForm.formState.isSubmitting}
              className="w-full rounded-lg bg-brand px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-hover disabled:opacity-60"
            >
              {regForm.formState.isSubmitting ? "Creating workspace..." : "Create Workspace"}
            </button>
          </form>
        )}
      </Card>
    </div>
  );
}
