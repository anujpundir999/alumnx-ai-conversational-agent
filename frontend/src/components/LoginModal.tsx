"use client";

import React, { useState } from "react";
import { ArrowRight, Lock, MessageSquareText, Sparkles } from "lucide-react";

interface LoginModalProps {
  onLogin: (email: string, name: string) => Promise<void>;
  loading: boolean;
  error: string | null;
}

export function LoginModal({ onLogin, loading, error }: LoginModalProps) {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email.trim() || !name.trim()) return;
    await onLogin(email.trim(), name.trim());
  };

  const handleDemoLogin = async () => {
    await onLogin("evaluator@alumnx.com", "Alumnx Evaluator");
  };

  return (
    <div className="min-h-[100dvh] w-full flex flex-col bg-wa-panel">
      {/* Classic WhatsApp Web top teal band */}
      <div className="h-44 w-full bg-wa-teal px-6 flex items-start pt-8">
        <div className="max-w-3xl mx-auto w-full flex items-center gap-3 text-white">
          <div className="w-10 h-10 rounded-full bg-white/15 flex items-center justify-center border border-white/25">
            <MessageSquareText className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-lg font-semibold tracking-tight">Alumnx AI Labs</h1>
            <p className="text-xs text-white/80">
              Grounded Knowledge Assistant · Privacy-First Job Matcher
            </p>
          </div>
        </div>
      </div>

      <div className="-mt-20 px-4 pb-12 flex-1 flex items-start justify-center">
        <div className="w-full max-w-md bg-white rounded-xl border border-wa-divider shadow-sm p-7">
          <div className="mb-6">
            <h2 className="text-xl font-semibold text-wa-ink">Sign in to start chatting</h2>
            <p className="text-sm text-wa-muted mt-1.5 leading-relaxed">
              Use a test email so your conversation history, citations, and telemetry persist across sessions.
            </p>
          </div>

          <button
            type="button"
            onClick={handleDemoLogin}
            disabled={loading}
            className="w-full flex items-center justify-center gap-2 rounded-lg bg-wa-teal hover:bg-wa-teal-dark disabled:opacity-60 text-white font-medium py-2.5 px-4 text-sm transition-colors"
          >
            <Sparkles className="w-4 h-4" />
            {loading ? "Signing in..." : "Continue as Evaluator Demo"}
          </button>

          <div className="relative my-5">
            <div className="absolute inset-0 flex items-center">
              <div className="w-full border-t border-wa-divider" />
            </div>
            <div className="relative flex justify-center text-xs">
              <span className="bg-white px-3 text-wa-subtle">or enter test credentials</span>
            </div>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label htmlFor="login-name" className="block text-xs font-medium text-wa-muted mb-1">
                Name
              </label>
              <input
                id="login-name"
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Vijender Pochampally"
                className="w-full rounded-lg border border-wa-border bg-white px-3.5 py-2.5 text-sm text-wa-ink placeholder:text-wa-subtle/70 focus:outline-none focus:border-wa-teal focus:ring-2 focus:ring-wa-teal/15"
              />
            </div>

            <div>
              <label htmlFor="login-email" className="block text-xs font-medium text-wa-muted mb-1">
                Email
              </label>
              <input
                id="login-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@example.com"
                className="w-full rounded-lg border border-wa-border bg-white px-3.5 py-2.5 text-sm text-wa-ink placeholder:text-wa-subtle/70 focus:outline-none focus:border-wa-teal focus:ring-2 focus:ring-wa-teal/15"
              />
            </div>

            {error && (
              <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading || !email.trim() || !name.trim()}
              className="w-full flex items-center justify-center gap-2 rounded-lg border border-wa-teal text-wa-teal hover:bg-wa-teal-soft disabled:opacity-50 font-medium py-2.5 px-4 text-sm transition-colors"
            >
              Start session
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>

          <div className="mt-6 pt-4 border-t border-wa-divider flex items-center gap-2 text-xs text-wa-subtle">
            <Lock className="w-3.5 h-3.5 shrink-0 text-wa-teal" />
            <span>
              Resumes are parsed strictly in-memory with PII redaction. Nothing is saved to disk.
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
