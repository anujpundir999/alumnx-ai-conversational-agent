"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowLeft,
  Clock,
  Coins,
  Cpu,
  MessageSquare,
  RefreshCw,
  Search,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  api,
  formatDateShort,
  formatInr,
  formatStageName,
  formatTokens,
  formatUsd,
} from "@/lib/api";
import type {
  AnalyticsConversationRow,
  AnalyticsSummary,
  SentimentType,
} from "@/lib/types";

const STAGE_COLORS = ["#008069", "#0f766e", "#0284c7", "#4f46e5", "#b45309", "#64748b"];

function SentimentBadge({ value }: { value?: SentimentType | null }) {
  if (!value) {
    return <span className="text-[11px] text-wa-subtle">—</span>;
  }
  const styles: Record<SentimentType, string> = {
    HAPPY: "bg-emerald-50 text-emerald-800 border-emerald-200",
    NEUTRAL: "bg-amber-50 text-amber-800 border-amber-200",
    NOT_HAPPY: "bg-red-50 text-red-800 border-red-200",
  };
  const labels: Record<SentimentType, string> = {
    HAPPY: "Happy",
    NEUTRAL: "Neutral",
    NOT_HAPPY: "Not Happy",
  };
  return (
    <span className={`inline-block text-[11px] font-medium px-2 py-0.5 rounded-full border ${styles[value]}`}>
      {labels[value]}
    </span>
  );
}

export default function DashboardPage() {
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [rows, setRows] = useState<AnalyticsConversationRow[]>([]);
  const [totalRows, setTotalRows] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const pageSize = 15;

  const loadData = useCallback(async (q: string, p: number) => {
    setLoading(true);
    setError(null);
    try {
      const [sumRes, convRes] = await Promise.all([
        api.getAnalyticsSummary(),
        api.getAnalyticsConversations(q, p, pageSize),
      ]);
      setSummary(sumRes);
      setRows(convRes.items);
      setTotalRows(convRes.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load analytics data.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => {
      loadData(search, page);
    }, 200);
    return () => clearTimeout(timer);
  }, [search, page, loadData]);

  const sentimentChartData = summary
    ? [
        {
          label: "Happy",
          "Human Provided": summary.human_sentiment.HAPPY,
          "AI Evaluated": summary.ai_sentiment.HAPPY,
        },
        {
          label: "Neutral",
          "Human Provided": summary.human_sentiment.NEUTRAL,
          "AI Evaluated": summary.ai_sentiment.NEUTRAL,
        },
        {
          label: "Not Happy",
          "Human Provided": summary.human_sentiment.NOT_HAPPY,
          "AI Evaluated": summary.ai_sentiment.NOT_HAPPY,
        },
      ]
    : [];

  const stageChartData = (summary?.stage_breakdown || []).map((s) => ({
    ...s,
    stageLabel: formatStageName(s.stage),
  }));

  const totalPages = Math.max(1, Math.ceil(totalRows / pageSize));

  return (
    <div className="min-h-[100dvh] bg-wa-panel text-wa-ink">
      {/* Top Bar */}
      <header className="sticky top-0 z-10 bg-white border-b border-wa-border px-4 sm:px-6 h-16 flex items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 rounded-lg border border-wa-border hover:border-wa-teal hover:text-wa-teal px-2.5 py-1.5 text-xs font-medium text-wa-ink transition-colors shrink-0"
          >
            <ArrowLeft className="w-4 h-4" />
            <span className="hidden sm:inline">Back to Chat</span>
          </Link>
          <div className="min-w-0">
            <h1 className="text-sm sm:text-base font-semibold text-wa-ink truncate">
              Alumnx AI Labs — Analytics Dashboard
            </h1>
            <p className="text-[11px] text-wa-subtle truncate">
              Telemetry on gemini-3.1-flash-lite · USD / INR (1 USD = ₹{summary?.usd_to_inr_rate ?? 86})
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => loadData(search, page)}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-lg bg-wa-teal hover:bg-wa-teal-dark disabled:opacity-60 text-white px-3 py-1.5 text-xs font-medium transition-colors shrink-0"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </header>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-6">
        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        {/* KPI Cards */}
        <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
          <div className="bg-white rounded-xl border border-wa-divider p-4 shadow-[0_1px_2px_rgba(17,27,33,0.03)]">
            <div className="flex items-center justify-between text-wa-subtle text-xs">
              <span>Total Conversations</span>
              <MessageSquare className="w-4 h-4 text-wa-teal" />
            </div>
            <p className="text-2xl font-semibold font-mono tabular-nums mt-2">
              {summary ? formatTokens(summary.total_conversations) : "—"}
            </p>
            <p className="text-[11px] text-wa-subtle mt-1">
              {summary ? `${formatTokens(summary.total_messages)} messages` : "Loading"}
            </p>
          </div>

          <div className="bg-white rounded-xl border border-wa-divider p-4 shadow-[0_1px_2px_rgba(17,27,33,0.03)]">
            <div className="flex items-center justify-between text-wa-subtle text-xs">
              <span>Total Tokens</span>
              <Cpu className="w-4 h-4 text-wa-teal" />
            </div>
            <p className="text-2xl font-semibold font-mono tabular-nums mt-2">
              {summary ? formatTokens(summary.total_tokens) : "—"}
            </p>
            <p className="text-[11px] text-wa-subtle font-mono tabular-nums mt-1">
              {summary
                ? `${formatTokens(summary.total_input_tokens)} in / ${formatTokens(summary.total_output_tokens)} out`
                : "Loading"}
            </p>
          </div>

          <div className="bg-white rounded-xl border border-wa-divider p-4 shadow-[0_1px_2px_rgba(17,27,33,0.03)]">
            <div className="flex items-center justify-between text-wa-subtle text-xs">
              <span>Estimated Cost</span>
              <Coins className="w-4 h-4 text-wa-teal" />
            </div>
            <p className="text-2xl font-semibold font-mono tabular-nums mt-2">
              {summary ? formatInr(summary.total_cost_inr) : "—"}
            </p>
            <p className="text-[11px] text-wa-subtle font-mono tabular-nums mt-1">
              {summary ? `${formatUsd(summary.total_cost_usd)} USD` : "Loading"}
            </p>
          </div>

          <div className="bg-white rounded-xl border border-wa-divider p-4 shadow-[0_1px_2px_rgba(17,27,33,0.03)]">
            <div className="flex items-center justify-between text-wa-subtle text-xs">
              <span>Avg Stage Latency</span>
              <Clock className="w-4 h-4 text-wa-teal" />
            </div>
            <p className="text-2xl font-semibold font-mono tabular-nums mt-2">
              {summary ? `${summary.avg_latency_ms}ms` : "—"}
            </p>
            <p className="text-[11px] text-wa-subtle mt-1">Across all LLM stages</p>
          </div>

          <div className="bg-amber-50/80 rounded-xl border border-amber-300/80 p-4 shadow-[0_1px_2px_rgba(17,27,33,0.03)]">
            <div className="flex items-center justify-between text-amber-900 text-xs font-medium">
              <span>Silent Dissatisfaction</span>
              <AlertTriangle className="w-4 h-4 text-amber-700" />
            </div>
            <p className="text-2xl font-semibold font-mono tabular-nums text-amber-950 mt-2">
              {summary ? summary.silent_dissatisfaction_count : "—"}
            </p>
            <p className="text-[11px] text-amber-800 mt-1">
              Unrated replies AI flagged Not Happy
            </p>
          </div>
        </section>

        {/* Charts Row 1: Human vs AI Sentiment & Question Categories */}
        <section className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="bg-white rounded-xl border border-wa-divider p-5">
            <div className="mb-4">
              <h2 className="text-sm font-semibold text-wa-ink">
                Human Provided vs. AI Evaluated Sentiment
              </h2>
              <p className="text-xs text-wa-subtle mt-0.5">
                Explicit user button feedback strictly separated from async AI inference.
              </p>
            </div>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={sentimentChartData} barGap={6}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e9edef" vertical={false} />
                  <XAxis dataKey="label" tick={{ fontSize: 12, fill: "#54656f" }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#54656f" }} />
                  <Tooltip
                    contentStyle={{
                      borderRadius: "8px",
                      border: "1px solid #d1d7db",
                      fontSize: "12px",
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: "12px" }} />
                  <Bar dataKey="Human Provided" fill="#008069" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="AI Evaluated" fill="#0284c7" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="bg-white rounded-xl border border-wa-divider p-5">
            <div className="mb-4">
              <h2 className="text-sm font-semibold text-wa-ink">Question Categories</h2>
              <p className="text-xs text-wa-subtle mt-0.5">
                Distribution of user intents classified asynchronously via gemini-3.1-flash-lite.
              </p>
            </div>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={summary?.question_categories || []}
                  layout="vertical"
                  margin={{ left: 24, right: 16 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#e9edef" horizontal={false} />
                  <XAxis type="number" allowDecimals={false} tick={{ fontSize: 12, fill: "#54656f" }} />
                  <YAxis
                    type="category"
                    dataKey="category"
                    width={120}
                    tick={{ fontSize: 11, fill: "#111b21" }}
                  />
                  <Tooltip
                    contentStyle={{
                      borderRadius: "8px",
                      border: "1px solid #d1d7db",
                      fontSize: "12px",
                    }}
                  />
                  <Bar dataKey="count" name="Queries" fill="#0f766e" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </section>

        {/* Stage-Wise Cost Breakdown */}
        <section className="grid grid-cols-1 lg:grid-cols-5 gap-5">
          <div className="lg:col-span-2 bg-white rounded-xl border border-wa-divider p-5">
            <h2 className="text-sm font-semibold text-wa-ink">Stage-Wise Cost (INR)</h2>
            <p className="text-xs text-wa-subtle mt-0.5 mb-4">
              Token economics broken down by LangGraph pipeline stage.
            </p>
            <div className="h-60 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={stageChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e9edef" vertical={false} />
                  <XAxis
                    dataKey="stageLabel"
                    tick={{ fontSize: 10, fill: "#54656f" }}
                    interval={0}
                    angle={-18}
                    textAnchor="end"
                    height={52}
                  />
                  <YAxis tick={{ fontSize: 11, fill: "#54656f" }} />
                  <Tooltip
                    formatter={(val: number) => [formatInr(val), "Cost (INR)"]}
                    contentStyle={{
                      borderRadius: "8px",
                      border: "1px solid #d1d7db",
                      fontSize: "12px",
                    }}
                  />
                  <Bar dataKey="cost_inr" radius={[4, 4, 0, 0]}>
                    {stageChartData.map((_, idx) => (
                      <Cell key={idx} fill={STAGE_COLORS[idx % STAGE_COLORS.length]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="lg:col-span-3 bg-white rounded-xl border border-wa-divider p-5 overflow-hidden">
            <h2 className="text-sm font-semibold text-wa-ink mb-3">Pipeline Stage Ledger</h2>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-wa-subtle border-b border-wa-border">
                    <th className="py-2 pr-3 font-medium">Stage</th>
                    <th className="py-2 px-2 font-medium text-right">Calls</th>
                    <th className="py-2 px-2 font-medium text-right">Tokens</th>
                    <th className="py-2 px-2 font-medium text-right">Cost (USD)</th>
                    <th className="py-2 px-2 font-medium text-right">Cost (INR)</th>
                    <th className="py-2 pl-2 font-medium text-right">Avg Latency</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-wa-divider font-mono tabular-nums">
                  {stageChartData.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="py-6 text-center text-wa-subtle font-sans">
                        No telemetry logged yet. Start a chat to see live stage costs.
                      </td>
                    </tr>
                  ) : (
                    stageChartData.map((s) => (
                      <tr key={s.stage}>
                        <td className="py-2.5 pr-3 font-sans font-medium text-wa-ink">
                          {s.stageLabel}
                        </td>
                        <td className="py-2.5 px-2 text-right">{s.calls}</td>
                        <td className="py-2.5 px-2 text-right">{formatTokens(s.total_tokens)}</td>
                        <td className="py-2.5 px-2 text-right">{formatUsd(s.cost_usd)}</td>
                        <td className="py-2.5 px-2 text-right text-wa-teal font-medium">
                          {formatInr(s.cost_inr)}
                        </td>
                        <td className="py-2.5 pl-2 text-right">{s.avg_latency_ms}ms</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </section>

        {/* Searchable Conversation-Level Analytics Table */}
        <section className="bg-white rounded-xl border border-wa-divider overflow-hidden">
          <div className="p-5 border-b border-wa-divider flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-wa-ink">Conversation Analytics</h2>
              <p className="text-xs text-wa-subtle mt-0.5">
                {totalRows} total conversation(s) with per-session tokens, costs, and dual sentiment.
              </p>
            </div>
            <div className="relative w-full sm:w-64">
              <Search className="w-4 h-4 text-wa-subtle absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                placeholder="Search title or email"
                className="w-full rounded-lg bg-wa-panel pl-9 pr-3 py-2 text-xs text-wa-ink placeholder:text-wa-subtle focus:outline-none focus:ring-2 focus:ring-wa-teal/20"
              />
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-wa-panel/50">
                <tr className="text-left text-wa-subtle border-b border-wa-divider">
                  <th className="py-2.5 px-4 font-medium">Conversation</th>
                  <th className="py-2.5 px-3 font-medium">User</th>
                  <th className="py-2.5 px-3 font-medium">Category</th>
                  <th className="py-2.5 px-3 font-medium">Human Feedback</th>
                  <th className="py-2.5 px-3 font-medium">AI Sentiment</th>
                  <th className="py-2.5 px-3 font-medium text-right">Tokens</th>
                  <th className="py-2.5 px-3 font-medium text-right">Cost</th>
                  <th className="py-2.5 px-4 font-medium text-right">Updated</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-wa-divider">
                {rows.length === 0 ? (
                  <tr>
                    <td colSpan={8} className="py-8 text-center text-wa-subtle">
                      No matching conversations found.
                    </td>
                  </tr>
                ) : (
                  rows.map((row) => (
                    <tr key={row.id} className="hover:bg-wa-panel/40">
                      <td className="py-3 px-4">
                        <p className="font-medium text-wa-ink max-w-[240px] truncate">{row.title}</p>
                        {row.silent_dissatisfaction && (
                          <span className="inline-flex items-center gap-1 mt-1 text-[10px] font-medium text-amber-800 bg-amber-50 border border-amber-200 px-1.5 py-0.5 rounded-full">
                            <AlertTriangle className="w-3 h-3" />
                            Silent Dissatisfaction
                          </span>
                        )}
                      </td>
                      <td className="py-3 px-3">
                        <p className="text-wa-ink">{row.user_name}</p>
                        <p className="text-[11px] text-wa-subtle">{row.user_email}</p>
                      </td>
                      <td className="py-3 px-3 text-wa-muted">
                        {row.primary_category || "—"}
                      </td>
                      <td className="py-3 px-3">
                        <SentimentBadge value={row.human_sentiment} />
                      </td>
                      <td className="py-3 px-3">
                        <SentimentBadge value={row.ai_sentiment} />
                      </td>
                      <td className="py-3 px-3 text-right font-mono tabular-nums">
                        {formatTokens(row.total_tokens)}
                      </td>
                      <td className="py-3 px-3 text-right font-mono tabular-nums">
                        <p className="text-wa-ink">{formatInr(row.total_cost_inr)}</p>
                        <p className="text-[10px] text-wa-subtle">{formatUsd(row.total_cost_usd)}</p>
                      </td>
                      <td className="py-3 px-4 text-right text-wa-subtle whitespace-nowrap">
                        {formatDateShort(row.updated_at)}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {totalPages > 1 && (
            <div className="px-4 py-3 border-t border-wa-divider flex items-center justify-between text-xs text-wa-muted">
              <span>
                Page {page} of {totalPages}
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="px-3 py-1 rounded border border-wa-border hover:bg-wa-panel disabled:opacity-40"
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  className="px-3 py-1 rounded border border-wa-border hover:bg-wa-panel disabled:opacity-40"
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
