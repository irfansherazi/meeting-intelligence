"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ChatPanel } from "./ChatPanel";
import { Sidebar } from "./Sidebar";
import { SourcePanel } from "./SourcePanel";
import * as api from "@/lib/api";
import type { AppConfig, ChatMessage, Citation, MeetingSummary, SourceTarget } from "@/lib/types";

let nextId = 0;
const newId = () => `m${++nextId}`;

export function Workspace() {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [meetings, setMeetings] = useState<MeetingSummary[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [scopeId, setScopeId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [source, setSource] = useState<SourceTarget | null>(null);
  const [busy, setBusy] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const nonceRef = useRef(0);

  const refreshMeetings = useCallback(async () => {
    try {
      setMeetings(await api.listMeetings());
      setLoadError(null);
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : "Could not load meetings.");
    }
  }, []);

  useEffect(() => {
    api.getConfig().then(setConfig).catch(() => setConfig(null));
    refreshMeetings();
  }, [refreshMeetings]);

  // Insights are extracted after the upload returns, so poll while any meeting is still pending.
  const hasPending = meetings?.some((m) => m.status === "indexed") ?? false;
  useEffect(() => {
    if (!hasPending) return;
    const timer = setInterval(refreshMeetings, 2000);
    return () => clearInterval(timer);
  }, [hasPending, refreshMeetings]);

  const openSource = useCallback((target: Omit<SourceTarget, "nonce">) => {
    setSource({ ...target, nonce: ++nonceRef.current });
  }, []);

  const openCitation = useCallback(
    (citation: Citation) =>
      openSource({
        meetingId: citation.meeting_id,
        startSeconds: citation.start_seconds,
        endSeconds: citation.end_seconds,
        tab: "transcript",
      }),
    [openSource],
  );

  const patchMessage = (id: string, patch: (message: ChatMessage) => ChatMessage) =>
    setMessages((current) => current.map((m) => (m.id === id ? patch(m) : m)));

  const ask = useCallback(
    async (question: string) => {
      if (busy || !question.trim()) return;
      const history = messages
        .filter((m) => m.content && !m.error && !m.passages)
        .map((m) => ({ role: m.role, content: m.content }));
      const answerId = newId();
      const blank: ChatMessage = { id: answerId, role: "assistant", content: "", steps: [], citations: [], pending: true };
      setMessages((current) => [
        ...current,
        { ...blank, id: newId(), role: "user", content: question.trim(), pending: false },
        blank,
      ]);
      setBusy(true);

      try {
        if (!config?.llm_configured) {
          // No model configured: fall back to showing the best-matching passages.
          const passages = await api.searchPassages(question, scopeId);
          patchMessage(answerId, (m) => ({ ...m, passages, pending: false }));
          return;
        }
        const controller = new AbortController();
        abortRef.current = controller;
        await api.streamChat(
          { question: question.trim(), history, meeting_id: scopeId },
          (event) => {
            patchMessage(answerId, (m) => {
              switch (event.type) {
                case "token":
                  return { ...m, content: m.content + event.text };
                case "reset":
                  return { ...m, content: "" };
                case "status":
                  return { ...m, steps: [...m.steps, event.message] };
                case "citations":
                  return { ...m, citations: event.citations };
                case "done":
                  return { ...m, stats: event, pending: false };
                case "error":
                  return { ...m, error: event.message, pending: false };
              }
            });
          },
          controller.signal,
        );
        patchMessage(answerId, (m) => ({ ...m, pending: false }));
      } catch (error) {
        const stopped = abortRef.current?.signal.aborted;
        patchMessage(answerId, (m) => ({
          ...m,
          pending: false,
          error: stopped ? undefined : error instanceof Error ? error.message : "Something went wrong.",
        }));
      } finally {
        abortRef.current = null;
        setBusy(false);
      }
    },
    [busy, config, messages, scopeId],
  );

  const rate = useCallback(async (message: ChatMessage, rating: 1 | -1) => {
    if (!message.stats) return;
    patchMessage(message.id, (m) => ({ ...m, rating }));
    await api.sendFeedback(message.stats.trace_id, rating).catch(() => undefined);
  }, []);

  const removeMeeting = useCallback(
    async (id: string) => {
      await api.deleteMeeting(id);
      if (scopeId === id) setScopeId(null);
      if (source?.meetingId === id) setSource(null);
      await refreshMeetings();
    },
    [refreshMeetings, scopeId, source],
  );

  const scope = meetings?.find((m) => m.id === scopeId) ?? null;

  return (
    <div className="flex h-full min-h-0">
      <Sidebar
        meetings={meetings}
        loadError={loadError}
        scopeId={scopeId}
        onScope={setScopeId}
        onOpen={(id) => openSource({ meetingId: id, tab: "insights" })}
        onDelete={removeMeeting}
        onChanged={refreshMeetings}
      />
      <ChatPanel
        config={config}
        scope={scope}
        hasMeetings={(meetings?.length ?? 0) > 0}
        messages={messages}
        busy={busy}
        onAsk={ask}
        onStop={() => abortRef.current?.abort()}
        onClear={() => setMessages([])}
        onCitation={openCitation}
        onRate={rate}
      />
      {source && <SourcePanel target={source} onClose={() => setSource(null)} onJump={openSource} />}
    </div>
  );
}
