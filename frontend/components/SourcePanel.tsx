"use client";

import { useEffect, useRef, useState } from "react";
import * as api from "@/lib/api";
import { formatDate, formatDuration, formatTime, initials, speakerStyle } from "@/lib/format";
import type { Insight, MeetingDetail, SourceTarget } from "@/lib/types";

interface Props {
  target: SourceTarget;
  onClose: () => void;
  onJump: (target: Omit<SourceTarget, "nonce">) => void;
}

export function SourcePanel({ target, onClose, onJump }: Props) {
  // Keyed by meeting id so a stale response for a previous meeting is never shown.
  const [result, setResult] = useState<{ id: string; meeting?: MeetingDetail; error?: string } | null>(null);
  const firstHighlight = useRef<HTMLLIElement | null>(null);
  const tab = target.tab ?? "transcript";
  const setTab = (next: "transcript" | "insights") => onJump({ ...target, tab: next });

  useEffect(() => {
    let cancelled = false;
    const id = target.meetingId;
    api
      .getMeeting(id)
      .then((meeting) => !cancelled && setResult({ id, meeting }))
      .catch((err) => {
        const error = err instanceof Error ? err.message : "Could not load the meeting.";
        if (!cancelled) setResult({ id, error });
      });
    return () => {
      cancelled = true;
    };
  }, [target.meetingId]);

  const current = result?.id === target.meetingId ? result : null;
  const loaded = current?.meeting ?? null;
  const error = current?.error ?? null;

  useEffect(() => {
    if (loaded && tab === "transcript" && target.startSeconds !== undefined) {
      firstHighlight.current?.scrollIntoView({ block: "center", behavior: "smooth" });
    }
  }, [loaded, tab, target.nonce, target.startSeconds]);

  const isHighlighted = (index: number) => {
    if (!loaded || target.startSeconds === undefined) return false;
    const start = loaded.utterances[index].start_seconds;
    const end = target.endSeconds ?? target.startSeconds;
    // A chunk ends where the next one starts, so the end bound is exclusive unless the range is a single moment.
    return start >= target.startSeconds && (start < end || start === target.startSeconds);
  };
  const firstIndex = loaded?.utterances.findIndex((_, index) => isHighlighted(index)) ?? -1;

  const decisions = loaded?.insights.filter((i) => i.kind === "decision") ?? [];
  const actions = loaded?.insights.filter((i) => i.kind === "action_item") ?? [];
  const jump = (insight: Insight) =>
    onJump({ meetingId: target.meetingId, startSeconds: insight.start_seconds, tab: "transcript" });

  return (
    <aside className="flex w-[26rem] shrink-0 flex-col border-l border-line bg-white" aria-label="Source">
      <header className="border-b border-line px-5 pt-4">
        <div className="flex items-start gap-3">
          <div className="min-w-0">
            <h2 className="text-sm font-semibold leading-snug">{loaded?.title ?? "Loading…"}</h2>
            {loaded && (
              <p className="mt-0.5 text-xs text-muted">
                {formatDate(loaded.meeting_date)} · {formatDuration(loaded.duration_seconds)} ·{" "}
                {loaded.participants.join(", ")}
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close source panel"
            className="ml-auto rounded-md px-2 py-0.5 text-lg leading-none text-muted hover:bg-black/5"
          >
            ×
          </button>
        </div>
        <div className="mt-3 flex gap-4 text-sm" role="tablist">
          {(["transcript", "insights"] as const).map((name) => (
            <button
              key={name}
              type="button"
              role="tab"
              aria-selected={tab === name}
              onClick={() => setTab(name)}
              className={`-mb-px border-b-2 pb-2 capitalize ${
                tab === name ? "border-accent font-medium text-accent" : "border-transparent text-muted hover:text-ink"
              }`}
            >
              {name === "insights" ? `Insights (${decisions.length + actions.length})` : name}
            </button>
          ))}
        </div>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto">
        {error && <p className="m-5 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</p>}

        {loaded && tab === "transcript" && (
          <ol className="py-2">
            {loaded.utterances.map((utterance, index) => (
              <li
                key={`${utterance.idx}-${isHighlighted(index) ? target.nonce : 0}`}
                ref={index === firstIndex ? firstHighlight : undefined}
                className={`flex gap-3 px-5 py-2 ${isHighlighted(index) ? "utterance-highlight" : ""}`}
              >
                <span
                  className={`mt-0.5 grid size-7 shrink-0 place-items-center rounded-full text-[10px] font-semibold ${speakerStyle(utterance.speaker)}`}
                >
                  {initials(utterance.speaker)}
                </span>
                <div className="min-w-0">
                  <p className="text-xs">
                    <span className="font-medium">{utterance.speaker}</span>{" "}
                    <span className="font-mono text-muted">{formatTime(utterance.start_seconds)}</span>
                  </p>
                  <p className="text-sm leading-relaxed">{utterance.text}</p>
                </div>
              </li>
            ))}
          </ol>
        )}

        {loaded && tab === "insights" && (
          <div className="space-y-6 p-5">
            {loaded.status !== "ready" && (
              <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900">
                {loaded.status === "indexed"
                  ? "Insights are still being extracted. The transcript is already searchable."
                  : (loaded.status_detail ?? "Insights are not available for this meeting.")}
              </p>
            )}
            {loaded.summary && (
              <section>
                <SectionTitle>Summary</SectionTitle>
                <p className="text-sm leading-relaxed">{loaded.summary}</p>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {loaded.topics.map((topic) => (
                    <span key={topic} className="rounded-full bg-black/5 px-2 py-0.5 text-xs">
                      {topic}
                    </span>
                  ))}
                </div>
              </section>
            )}
            {decisions.length > 0 && (
              <section>
                <SectionTitle>Decisions</SectionTitle>
                <ul className="space-y-1.5">
                  {decisions.map((decision) => (
                    <InsightRow key={decision.id} insight={decision} onJump={jump} />
                  ))}
                </ul>
              </section>
            )}
            {actions.length > 0 && (
              <section>
                <SectionTitle>Action items</SectionTitle>
                <ul className="space-y-1.5">
                  {actions.map((action) => (
                    <InsightRow key={action.id} insight={action} onJump={jump} />
                  ))}
                </ul>
              </section>
            )}
          </div>
        )}
      </div>
    </aside>
  );
}

function SectionTitle({ children }: { children: React.ReactNode }) {
  return <h3 className="mb-2 text-[11px] font-medium uppercase tracking-wider text-muted">{children}</h3>;
}

function InsightRow({ insight, onJump }: { insight: Insight; onJump: (insight: Insight) => void }) {
  return (
    <li>
      <button
        type="button"
        onClick={() => onJump(insight)}
        className="flex w-full gap-3 rounded-lg border border-line px-3 py-2 text-left hover:border-accent"
      >
        <span className="mt-0.5 shrink-0 font-mono text-xs text-accent">{formatTime(insight.start_seconds)}</span>
        <span className="min-w-0 text-sm">
          {insight.text}
          {(insight.owner || insight.due) && (
            <span className="mt-0.5 block text-xs text-muted">
              {[insight.owner, insight.due && `due ${insight.due}`].filter(Boolean).join(" · ")}
            </span>
          )}
        </span>
      </button>
    </li>
  );
}
