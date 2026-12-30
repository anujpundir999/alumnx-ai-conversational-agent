"use client";

import React from "react";
import { Briefcase, ExternalLink, GraduationCap, MapPin } from "lucide-react";
import type { JobRecommendation } from "@/lib/types";

interface JobCardProps {
  job: JobRecommendation;
}

export function JobCard({ job }: JobCardProps) {
  const scoreColor =
    job.match_score >= 80
      ? "bg-emerald-50 text-emerald-800 border-emerald-200"
      : job.match_score >= 60
      ? "bg-amber-50 text-amber-800 border-amber-200"
      : "bg-slate-100 text-slate-700 border-slate-200";

  return (
    <div className="rounded-lg border border-wa-divider bg-white p-3.5 shadow-[0_1px_1px_rgba(17,27,33,0.05)]">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h4 className="text-sm font-semibold text-wa-ink leading-snug">{job.title}</h4>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 mt-1 text-xs text-wa-muted">
            <span className="inline-flex items-center gap-1">
              <Briefcase className="w-3.5 h-3.5 text-wa-subtle" />
              {job.company}
            </span>
            <span className="inline-flex items-center gap-1">
              <MapPin className="w-3.5 h-3.5 text-wa-subtle" />
              {job.location}
              {job.work_mode ? ` · ${job.work_mode}` : ""}
            </span>
          </div>
        </div>
        <span
          className={`shrink-0 font-mono tabular-nums text-xs font-semibold px-2 py-1 rounded-md border ${scoreColor}`}
        >
          {job.match_score}% match
        </span>
      </div>

      {job.why_it_matches && job.why_it_matches.length > 0 && (
        <div className="mt-2.5">
          <p className="text-[11px] font-medium text-wa-subtle mb-1">Why it fits</p>
          <div className="flex flex-wrap gap-1.5">
            {job.why_it_matches.map((reason, idx) => (
              <span
                key={idx}
                className="text-[11px] bg-wa-teal-soft text-wa-teal px-2 py-0.5 rounded-full"
              >
                {reason}
              </span>
            ))}
          </div>
        </div>
      )}

      {job.missing_skills && job.missing_skills.length > 0 && (
        <div className="mt-2.5 rounded-md bg-amber-50/70 border border-amber-200/70 px-2.5 py-2">
          <p className="text-[11px] font-medium text-amber-900">
            Skill gap: <span className="font-normal">{job.missing_skills.join(", ")}</span>
          </p>
          {job.recommended_alumnx_program && (
            <p className="text-[11px] text-amber-800 mt-1 flex items-start gap-1.5">
              <GraduationCap className="w-3.5 h-3.5 shrink-0 mt-0.5 text-amber-700" />
              <span>{job.recommended_alumnx_program}</span>
            </p>
          )}
        </div>
      )}

      <div className="mt-3 pt-2.5 border-t border-wa-divider flex items-center justify-end">
        <a
          href={job.apply_link}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-wa-teal hover:text-wa-teal-dark hover:underline"
        >
          View &amp; apply on Alumnx
          <ExternalLink className="w-3.5 h-3.5" />
        </a>
      </div>
    </div>
  );
}
