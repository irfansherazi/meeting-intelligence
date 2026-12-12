"use client";

import { useEffect, useRef, useState } from "react";
import { Answer } from "./Answer";
import { formatDate } from "@/lib/format";
import type { AppConfig, ChatMessage, Citation, MeetingSummary } from "@/lib/types";

interface Props {
  config: AppConfig | null;
  scope: MeetingSummary | null;
  hasMeetings: boolean;
  messages: ChatMessage[];
  busy: boolean;
  onAsk: (question: string) => void;
  onStop: () => void;
  onClear: () => void;
  onCitation: (citation: Citation) => void;
  onRate: (message: ChatMessage, rating: 1 | -1) => void;
}

const SUGGESTIONS_ALL = [
  "What decisions have been made so far?",
  "List every open action item with its owner and due date.",
  "What could put the go-live date at risk?",
  "How did the enrolment target change over time?",
];

const SUGGESTIONS_ONE = [
  "Summarise this meeting in five bullet points.",
  "What was decided, and who pushed back?",
  "What are the action items from this meeting?",
  "What was left open?",
];

export function ChatPanel(props: Props) {
  const { config, scope, hasMeetings, messages, busy, onAsk, onStop, onClear, onCitation, onRate } = props;
  const [draft, setDraft] = useState("");
  const endRef = useRef<HTMLDivElement>(null);
  const lastContent = messages[messages.length - 1]?.content;

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [messages.length, lastContent]);

  const submit = () => {
    if (!draft.trim() || busy) return;
    onAsk(draft);
    setDraft("");
  };

  const modelOff = config !== null && !config.llm_configured;

  return (
    <main className="flex min-w-0 flex-1 flex-col">
      <header className="flex items-center gap-3 border-b border-line px-6 py-3">
        <div className="min-w-0">
          <p className="text-[11px] font-medium uppercase tracking-wider text-muted">Asking about</p>
          <p className="truncate text-sm font-semibold">
            {scope ? `${scope.title} · ${formatDate(scope.meeting_date)}` : "All meetings"}
          </p>
        </div>
        {messages.length > 0 && (
          <button
            type="button"
            onClick={onClear}
            disabled={busy}
            className="ml-auto rounded-md border border-line px-2.5 py-1 text-xs text-muted hover:bg-black/5 disabled:opacity-50"
          >
            New conversation
          </button>
        )}
      </header>

      {modelOff && (
        <p className="border-b border-amber-200 bg-amber-50 px-6 py-2 text-xs text-amber-900">
          No model key is configured, so questions return the best-matching transcript passages instead of a written
          answer. Add <code className="font-mono">ANTHROPIC_API_KEY</code> or{" "}
          <code className="font-mono">OPENAI_API_KEY</code> to <code className="font-mono">.env</code>{" "}
          and restart to turn on answers and insight extraction.
        </p>
      )}

      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-3xl flex-col gap-6 px-6 py-8">
          {messages.length === 0 ? (
            <EmptyState
              hasMeetings={hasMeetings}
              suggestions={scope ? SUGGESTIONS_ONE : SUGGESTIONS_ALL}
              onPick={onAsk}
              disabled={busy}
            />
          ) : (
            messages.map((message) =>
              message.role === "user" ? (
                <div key={message.id} className="self-end rounded-2xl rounded-br-md bg-ink px-4 py-2.5 text-sm text-white">
                  {message.content}
                </div>
              ) : (
                <Answer key={message.id} message={message} onCitation={onCitation} onRate={onRate} />
              ),
            )
          )}
          <div ref={endRef} />
        </div>
      </div>

      <div className="border-t border-line bg-white/60 px-6 py-4">
        <form
          className="mx-auto flex max-w-3xl items-end gap-2 rounded-2xl border border-line bg-white px-3 py-2 shadow-sm focus-within:border-accent"
          onSubmit={(event) => {
            event.preventDefault();
            submit();
          }}
        >
          <textarea
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                submit();
              }
            }}
            rows={1}
            maxLength={2000}
            disabled={!hasMeetings}
            placeholder={hasMeetings ? "Ask about a decision, an action item, or what someone said…" : "Upload a transcript to start"}
            aria-label="Question"
            className="max-h-40 min-h-9 flex-1 resize-none bg-transparent px-1 py-1.5 text-sm outline-none placeholder:text-muted [field-sizing:content]"
          />
          {busy && !modelOff ? (
            <button type="button" onClick={onStop} className="rounded-lg border border-line px-3 py-1.5 text-sm hover:bg-black/5">
              Stop
            </button>
          ) : (
            <button
              type="submit"
              disabled={!draft.trim() || busy}
              className="rounded-lg bg-accent px-3.5 py-1.5 text-sm font-medium text-white hover:opacity-90 disabled:opacity-40"
            >
              Ask
            </button>
          )}
        </form>
        <p className="mx-auto mt-1.5 max-w-3xl px-1 text-[11px] text-muted">
          Answers come only from the uploaded transcripts. Click a numbered source to see the moment it was said.
        </p>
      </div>
    </main>
  );
}

function EmptyState({
  hasMeetings,
  suggestions,
  onPick,
  disabled,
}: {
  hasMeetings: boolean;
  suggestions: string[];
  onPick: (question: string) => void;
  disabled: boolean;
}) {
  return (
    <div className="mt-[12vh] text-center">
      <h2 className="text-2xl font-semibold tracking-tight">What do you need from your meetings?</h2>
      <p className="mx-auto mt-2 max-w-md text-sm text-muted">
        {hasMeetings
          ? "Ask in plain language. Pick a meeting on the left to narrow the question, or ask across all of them."
          : "Upload a transcript with speaker names and timestamps, or load the sample meetings from the sidebar."}
      </p>
      {hasMeetings && (
        <div className="mx-auto mt-6 grid max-w-xl gap-2 sm:grid-cols-2">
          {suggestions.map((question) => (
            <button
              key={question}
              type="button"
              disabled={disabled}
              onClick={() => onPick(question)}
              className="rounded-xl border border-line bg-white px-3.5 py-3 text-left text-sm transition hover:border-accent hover:bg-accent-soft/40 disabled:opacity-50"
            >
              {question}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
