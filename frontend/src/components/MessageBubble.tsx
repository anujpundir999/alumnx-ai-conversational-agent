"use client";

import React, { useState } from "react";
import {
  BookOpen,
  CheckCheck,
  ChevronDown,
  ChevronUp,
  Cpu,
  FileText,
  Frown,
  Meh,
  ShieldCheck,
  Smile,
} from "lucide-react";
import {
  formatInr,
  formatStageName,
  formatTime,
  formatTokens,
  formatUsd,
} from "@/lib/api";
import type { ChatMessage, CitationItem, SentimentType } from "@/lib/types";
import { JobCard } from "./JobCard";

interface MessageBubbleProps {
  message: ChatMessage;
  onFeedback: (messageId: string, sentiment: SentimentType) => Promise<void>;
  onSelectCitation: (citation: CitationItem) => void;
}

function renderFormattedInline(text: string): React.ReactNode[] {
  // Lightweight inline bold (**text**) and bracket citation highlighting
  const parts = text.split(/(\*\*[^*]+\*\*|\[[^\]]{3,60}\])/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return (
        <strong key={idx} className="font-semibold text-wa-ink">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("[") && part.endsWith("]") && !part.startsWith("[REDACTED")) {
      return (
        <span
          key={idx}
          className="inline-block text-[11px] font-medium px-1.5 py-0.2 rounded bg-wa-teal-soft text-wa-teal align-baseline"
        >
          {part}
        </span>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

function renderMessageBody(content: string): React.ReactNode {
  const lines = content.split("\n");
  const blocks: React.ReactNode[] = [];
  let listItems: string[] = [];

  const flushList = (keyPrefix: string) => {
    if (listItems.length === 0) return;
    blocks.push(
      <ul key={`${keyPrefix}-ul`} className="list-disc pl-5 space-y-1 my-1.5">
        {listItems.map((item, i) => (
          <li key={i} className="text-[14px] leading-relaxed text-wa-ink">
            {renderFormattedInline(item)}
          </li>
        ))}
      </ul>
    );
    listItems = [];
  };

  lines.forEach((rawLine, idx) => {
    const line = rawLine.trim();
    if (!line) {
      flushList(`empty-${idx}`);
      return;
    }
    if (/^[-*•]\s+/.test(line)) {
      listItems.push(line.replace(/^[-*•]\s+/, ""));
      return;
    }
    flushList(`line-${idx}`);
    blocks.push(
      <p key={`p-${idx}`} className="text-[14px] leading-relaxed text-wa-ink whitespace-pre-wrap">
        {renderFormattedInline(line)}
      </p>
    );
  });
  flushList("end");
  return <div className="space-y-1.5">{blocks}</div>;
}

export function MessageBubble({
  message,
  onFeedback,
  onSelectCitation,
}: MessageBubbleProps) {
  const [showTelemetry, setShowTelemetry] = useState(false);
  const [submittingFb, setSubmittingFb] = useState(false);

  const isUser = message.role === "user";
  const meta = message.metadata_json || {};
  const citations = meta.citations || [];
  const jobs = meta.job_recommendations || [];
  const attachment = meta.attachment;
  const pii = meta.pii_redacted || attachment?.pii_redacted;

  const handleFeedbackClick = async (sentiment: SentimentType) => {
    if (submittingFb) return;
    setSubmittingFb(true);
    try {
      await onFeedback(message.id, sentiment);
    } finally {
      setSubmittingFb(false);
    }
  };

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] sm:max-w-[70%] rounded-lg rounded-tr-none bg-wa-out px-3.5 py-2.5 shadow-[0_1px_1px_rgba(17,27,33,0.08)]">
          {attachment && (
            <div className="mb-2 flex items-center gap-2 rounded-md bg-white/70 border border-emerald-200/80 px-2.5 py-2">
              <FileText className="w-4 h-4 text-wa-teal shrink-0" />
              <div className="min-w-0 flex-1">
                <p className="text-xs font-medium text-wa-ink truncate">{attachment.filename}</p>
                <p className="text-[10px] text-wa-muted">
                  {attachment.file_type.toUpperCase()} · {attachment.pages} page(s) · processed in-memory
                </p>
              </div>
            </div>
          )}
          <p className="text-[14px] leading-relaxed text-wa-ink whitespace-pre-wrap">
            {message.content}
          </p>
          <div className="flex items-center justify-end gap-1 mt-1">
            <span className="text-[10px] text-wa-subtle">{formatTime(message.created_at)}</span>
            <CheckCheck className="w-3.5 h-3.5 text-wa-tick" />
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="flex justify-start">
      <div className="max-w-[92%] sm:max-w-[78%] space-y-2">
        <div className="rounded-lg rounded-tl-none bg-white px-4 py-3 shadow-[0_1px_1px_rgba(17,27,33,0.08)] border border-wa-divider/60">
          {pii && (
            <div className="mb-2.5 inline-flex items-center gap-1.5 rounded-full bg-emerald-50 border border-emerald-200 px-2.5 py-1 text-[11px] font-medium text-emerald-800">
              <ShieldCheck className="w-3.5 h-3.5 shrink-0" />
              <span>
                In-memory only · PII redacted ({pii.emails} email, {pii.phones} phone, {pii.addresses} address)
              </span>
            </div>
          )}

          {meta.refused && (
            <div className="mb-2 inline-flex items-center gap-1.5 rounded-full bg-amber-50 border border-amber-200 px-2.5 py-0.5 text-[11px] font-medium text-amber-800">
              Strict KB refusal gate
            </div>
          )}

          {renderMessageBody(message.content)}

          {/* Clickable KB Citation Chips */}
          {citations.length > 0 && (
            <div className="mt-3 pt-2.5 border-t border-wa-divider flex flex-wrap items-center gap-1.5">
              <span className="text-[11px] text-wa-subtle inline-flex items-center gap-1 mr-0.5">
                <BookOpen className="w-3 h-3" />
                Sources:
              </span>
              {citations.map((cit) => (
                <button
                  key={cit.chunk_id}
                  type="button"
                  onClick={() => onSelectCitation(cit)}
                  className="text-[11px] font-medium px-2 py-0.5 rounded-md bg-wa-teal-soft text-wa-teal hover:bg-wa-teal hover:text-white border border-wa-teal/20 transition-colors"
                >
                  [{cit.section}] · p.{cit.pages}
                </button>
              ))}
            </div>
          )}

          {/* Footer: Human feedback buttons + expandable telemetry + timestamp */}
          <div className="mt-2.5 pt-2 border-t border-wa-divider/70 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-1">
              {(
                [
                  { value: "HAPPY", label: "Happy", Icon: Smile, active: "bg-emerald-100 text-emerald-800 border-emerald-300" },
                  { value: "NEUTRAL", label: "Neutral", Icon: Meh, active: "bg-amber-100 text-amber-800 border-amber-300" },
                  { value: "NOT_HAPPY", label: "Not Happy", Icon: Frown, active: "bg-red-100 text-red-800 border-red-300" },
                ] as const
              ).map(({ value, label, Icon, active }) => {
                const isSelected = message.human_sentiment === value;
                return (
                  <button
                    key={value}
                    type="button"
                    disabled={submittingFb}
                    onClick={() => handleFeedbackClick(value)}
                    title={`Mark response as ${label}`}
                    className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] border transition-colors ${
                      isSelected
                        ? active
                        : "border-transparent text-wa-subtle hover:bg-wa-panel hover:text-wa-ink"
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5" />
                    <span className="hidden sm:inline">{label}</span>
                  </button>
                );
              })}
            </div>

            <div className="flex items-center gap-2 ml-auto">
              {message.telemetry && message.telemetry.total_tokens > 0 && (
                <button
                  type="button"
                  onClick={() => setShowTelemetry((prev) => !prev)}
                  className="inline-flex items-center gap-1 rounded-full bg-wa-panel hover:bg-wa-divider px-2 py-0.5 text-[10px] font-mono tabular-nums text-wa-muted transition-colors"
                >
                  <Cpu className="w-3 h-3 text-wa-teal" />
                  <span>{formatTokens(message.telemetry.total_tokens)} tok</span>
                  <span>·</span>
                  <span>{formatInr(message.telemetry.cost_inr)}</span>
                  <span>·</span>
                  <span>{message.telemetry.latency_ms}ms</span>
                  {showTelemetry ? (
                    <ChevronUp className="w-3 h-3" />
                  ) : (
                    <ChevronDown className="w-3 h-3" />
                  )}
                </button>
              )}
              <span className="text-[10px] text-wa-subtle">{formatTime(message.created_at)}</span>
            </div>
          </div>

          {/* Expanded stage-wise telemetry breakdown */}
          {showTelemetry && message.telemetry && (
            <div className="mt-2.5 rounded-md bg-wa-panel/80 border border-wa-divider p-2.5">
              <div className="flex items-center justify-between text-[11px] text-wa-muted mb-1.5">
                <span className="font-medium text-wa-ink">Stage-wise telemetry</span>
                <span className="font-mono tabular-nums">
                  {formatUsd(message.telemetry.cost_usd)} ({formatInr(message.telemetry.cost_inr)})
                </span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-[11px] font-mono tabular-nums">
                  <thead>
                    <tr className="text-left text-wa-subtle border-b border-wa-border/60">
                      <th className="py-1 pr-2 font-medium font-sans">Stage</th>
                      <th className="py-1 px-2 font-medium">In / Out</th>
                      <th className="py-1 px-2 font-medium">Cost</th>
                      <th className="py-1 pl-2 text-right font-medium">Latency</th>
                    </tr>
                  </thead>
                  <tbody>
                    {message.telemetry.stages.map((st, idx) => (
                      <tr key={idx} className="border-b border-wa-divider/60 last:border-0 text-wa-ink">
                        <td className="py-1 pr-2 font-sans">{formatStageName(st.stage)}</td>
                        <td className="py-1 px-2">
                          {st.input_tokens}/{st.output_tokens}
                        </td>
                        <td className="py-1 px-2">{formatInr(st.cost_inr)}</td>
                        <td className="py-1 pl-2 text-right">{st.latency_ms}ms</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>

        {/* Rich Job Recommendation Cards */}
        {jobs.length > 0 && (
          <div className="grid grid-cols-1 gap-2.5 pt-0.5">
            {jobs.map((job, idx) => (
              <JobCard key={`${job.title}-${idx}`} job={job} />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
