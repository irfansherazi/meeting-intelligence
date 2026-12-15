"use client";

import { useEffect, useRef, useState } from "react";
import { InsightsView } from "./InsightsView";
import { Transcript } from "./Transcript";
import { Button } from "./ui/Button";
import { Notice } from "./ui/Notice";
import { TabPanel, Tabs } from "./ui/Tabs";
import * as api from "@/lib/api";
import { formatDate, formatDuration } from "@/lib/format";
import type { MeetingDetail, SourceTab, SourceTarget } from "@/lib/types";

interface Props {
  target: SourceTarget;
  onClose: () => void;
  onJump: (target: Omit<SourceTarget, "nonce">) => void;
  onTab: (tab: SourceTab) => void;
}

export function SourcePanel({ target, onClose, onJump, onTab }: Props) {
  // Keyed by meeting id so a stale response for a previous meeting is never shown.
  const [result, setResult] = useState<{ id: string; meeting?: MeetingDetail; error?: string } | null>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const highlightRef = useRef<HTMLLIElement>(null);
  const handledNonce = useRef<number | null>(null);
  const tab = target.tab ?? "transcript";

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

  // Each request to open a source (a new nonce) moves the reader there once: to the quoted line when
  // there is one, otherwise to the heading. Switching tabs keeps the nonce, so focus stays on the tab.
  useEffect(() => {
    if (!loaded || handledNonce.current === target.nonce) return;
    handledNonce.current = target.nonce;
    const line = tab === "transcript" ? highlightRef.current : null;
    if (!line) {
      headingRef.current?.focus({ preventScroll: true });
      return;
    }
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    line.focus({ preventScroll: true });
    line.scrollIntoView({ block: "center", behavior: calm ? "auto" : "smooth" });
  }, [loaded, tab, target.nonce]);

  return (
    <>
      <header className="border-b border-line px-4 pt-4 sm:px-5">
        <div className="flex items-start gap-3">
          <div className="min-w-0">
            <h2 ref={headingRef} tabIndex={-1} className="text-sm font-semibold leading-snug outline-none">
              {loaded?.title ?? (error ? "Meeting unavailable" : "Loading…")}
            </h2>
            {loaded && (
              <p className="mt-0.5 text-xs text-muted">
                {formatDate(loaded.meeting_date)} · {formatDuration(loaded.duration_seconds)} ·{" "}
                {loaded.participants.join(", ")}
              </p>
            )}
          </div>
          <Button variant="ghost" size="icon" aria-label="Close source panel" onClick={onClose} className="-mt-1.5 ml-auto">
            ×
          </Button>
        </div>
        <div className="mt-3">
          <Tabs
            label="Meeting view"
            idPrefix="source"
            value={tab}
            onChange={onTab}
            tabs={[
              { id: "transcript", label: "Transcript" },
              { id: "insights", label: loaded ? `Insights (${loaded.insights.length})` : "Insights" },
            ]}
          />
        </div>
      </header>

      {/* Focusable so the keyboard can scroll a long transcript. */}
      <div tabIndex={0} role="region" aria-label="Meeting content" className="min-h-0 flex-1 overflow-y-auto -outline-offset-2">
        <TabPanel idPrefix="source" id={tab}>
          {error && (
            <Notice tone="error" className="m-5">
              {error}
            </Notice>
          )}
          {loaded && tab === "transcript" && (
            <Transcript utterances={loaded.utterances} target={target} highlightRef={highlightRef} />
          )}
          {loaded && tab === "insights" && (
            <InsightsView
              meeting={loaded}
              onJump={(insight) =>
                onJump({ meetingId: target.meetingId, startSeconds: insight.start_seconds, tab: "transcript" })
              }
            />
          )}
        </TabPanel>
      </div>
    </>
  );
}
