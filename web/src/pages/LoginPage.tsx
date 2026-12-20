import React, { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Anchor, Lock } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { apiClient, extractApiError } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { ErrorBanner } from "../components/ui";

const loginSchema = z.object({
  email: z.string().email("Valid corporate email is required"),
  password: z.string().min(8, "Password must be at least 8 characters"),
});

type LoginForm = z.infer<typeof loginSchema>;

export const LoginPage: React.FC = () => {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const [resetEmail, setResetEmail] = useState("");
  const [resetMsg, setResetMsg] = useState<string | null>(null);
  const [resetPreview, setResetPreview] = useState<string | null>(null);
  const [resetToken, setResetToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [showReset, setShowReset] = useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginForm>({ resolver: zodResolver(loginSchema) });

  const onSubmit = async (data: LoginForm) => {
    setError(null);
    try {
      await login(data.email, data.password);
      navigate("/");
    } catch (err) {
      setError(extractApiError(err));
    }
  };

  const handlePasswordReset = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setResetMsg(null);
    try {
      const resp = await apiClient.post("/auth/password-reset/request", { email: resetEmail });
      setResetMsg(resp.data.message);
      if (resp.data.reset_token_preview) {
        setResetPreview(resp.data.reset_token_preview);
        setResetToken(resp.data.reset_token_preview);
      } else {
        setResetPreview(null);
      }
    } catch (err) {
      setError(extractApiError(err));
    }
  };

  const handleConfirmReset = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setResetMsg(null);
    try {
      const resp = await apiClient.post("/auth/password-reset/confirm", {
        token: resetToken.trim(),
        new_password: newPassword,
      });
      setResetMsg(resp.data.message);
      setResetPreview(null);
      setResetToken("");
      setNewPassword("");
    } catch (err) {
      setError(extractApiError(err));
    }
  };

  return (
    <div className="min-h-screen bg-slate-100 flex items-center justify-center p-4">
      <div className="w-full max-w-md erp-card p-7">
        <div className="flex items-center gap-3 mb-6 pb-4 border-b border-slate-200">
          <div className="h-10 w-10 rounded bg-slate-900 text-white flex items-center justify-center">
            <Anchor className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-base font-semibold text-slate-900">Vyaara Freight Forwarding ERP</h1>
            <p className="text-xs text-slate-500">India → Dubai Sea Export Operations Console</p>
          </div>
        </div>

        <ErrorBanner message={error} />

        {!showReset ? (
          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
            <div>
              <label className="erp-label">Corporate Email</label>
              <input type="email" className="erp-input" placeholder="operations@company.com" {...register("email")} />
              {errors.email && <p className="mt-1 text-[11px] text-rose-600">{errors.email.message}</p>}
            </div>
            <div>
              <label className="erp-label">Password</label>
              <input type="password" className="erp-input" placeholder="••••••••••••" {...register("password")} />
              {errors.password && <p className="mt-1 text-[11px] text-rose-600">{errors.password.message}</p>}
            </div>
            <button type="submit" disabled={isSubmitting} className="w-full erp-btn-primary py-2.5">
              <Lock className="h-3.5 w-3.5" />
              {isSubmitting ? "Signing In..." : "Sign In"}
            </button>
            <div className="text-right">
              <button
                type="button"
                onClick={() => setShowReset(true)}
                className="text-xs text-slate-600 hover:text-slate-900 underline"
              >
                Forgot password?
              </button>
            </div>
          </form>
        ) : (
          <div className="space-y-4">
            <form onSubmit={handlePasswordReset} className="space-y-4">
              <p className="text-xs text-slate-600">
                Step 1: Enter your registered email to request a password reset token.
              </p>
              {resetMsg && (
                <div className="rounded bg-emerald-50 border border-emerald-200 p-2.5 text-xs text-emerald-800 space-y-1">
                  <div>{resetMsg}</div>
                  {resetPreview && (
                    <div className="font-mono text-[11px] break-all text-slate-700">
                      Dev/Test Token Preview: {resetPreview}
                    </div>
                  )}
                </div>
              )}
              <div>
                <label className="erp-label">Email</label>
                <input
                  type="email"
                  required
                  className="erp-input"
                  value={resetEmail}
                  onChange={(e) => setResetEmail(e.target.value)}
                />
              </div>
              <button type="submit" className="erp-btn-primary w-full">Send Reset Request</button>
            </form>

            <form onSubmit={handleConfirmReset} className="space-y-3 pt-3 border-t border-slate-200">
              <p className="text-xs text-slate-600">
                Step 2: Enter the reset token and your new password (min 10 characters).
              </p>
              <div>
                <label className="erp-label">Reset Token</label>
                <input
                  type="text"
                  required
                  className="erp-input font-mono text-xs"
                  placeholder="Paste reset token"
                  value={resetToken}
                  onChange={(e) => setResetToken(e.target.value)}
                />
              </div>
              <div>
                <label className="erp-label">New Password</label>
                <input
                  type="password"
                  required
                  minLength={10}
                  className="erp-input"
                  placeholder="At least 10 characters"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                />
              </div>
              <div className="flex gap-2">
                <button type="submit" className="erp-btn-primary flex-1">Confirm Password Reset</button>
                <button
                  type="button"
                  onClick={() => {
                    setShowReset(false);
                    setError(null);
                    setResetMsg(null);
                    setResetPreview(null);
                  }}
                  className="erp-btn-secondary"
                >
                  Back
                </button>
              </div>
            </form>
          </div>
        )}
      </div>
    </div>
  );
};
