"use client";

import { useEffect, useRef } from "react";
import { Answer } from "./Answer";
import { Composer } from "./Composer";
import { EmptyState } from "./EmptyState";
import { Button } from "./ui/Button";
import { SectionLabel } from "./ui/SectionLabel";
import { toPlainText } from "@/lib/answer";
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
  /** Set when the library is a drawer, which needs a button to open it. */
  onOpenLibrary?: () => void;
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

/** What a screen reader should hear: progress while waiting, then the whole answer once, not every token. */
export function announce(message: ChatMessage | undefined): string {
  if (!message || message.role === "user" || message.error) return "";
  if (message.pending) return message.steps.at(-1) ?? "Looking for an answer";
  if (message.passages) return `Found ${message.passages.length} matching passages.`;
  if (!message.content) return "";
  const count = message.citations.length;
  return `${toPlainText(message.content)}\n${count} ${count === 1 ? "source" : "sources"}.`;
}

export function ChatPanel(props: Props) {
  const { config, scope, hasMeetings, messages, busy, onAsk, onStop, onClear, onCitation, onRate, onOpenLibrary } = props;
  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const followRef = useRef(true);
  const last = messages.at(-1);

  // Follow the answer as it streams, unless the reader has scrolled up to read something else.
  useEffect(() => {
    const area = scrollRef.current;
    if (area && followRef.current) area.scrollTop = area.scrollHeight;
  }, [messages.length, last]);

  const ask = (question: string) => {
    followRef.current = true;
    onAsk(question);
  };

  const modelOff = config !== null && !config.llm_configured;

  return (
    <main id="main" tabIndex={-1} className="flex min-w-0 flex-1 flex-col outline-none">
      <h1 className="sr-only">Meeting Intelligence</h1>
      <header className="flex items-center gap-3 border-b border-line px-3 py-3 sm:px-6">
        {onOpenLibrary && (
          <Button variant="ghost" size="icon" aria-label="Open meeting library" onClick={onOpenLibrary}>
            ☰
          </Button>
        )}
        <div className="min-w-0">
          <SectionLabel>Asking about</SectionLabel>
          <p className="truncate text-sm font-semibold">
            {scope ? `${scope.title} · ${formatDate(scope.meeting_date)}` : "All meetings"}
          </p>
        </div>
        {messages.length > 0 && (
          <Button
            size="sm"
            disabled={busy}
            className="ml-auto shrink-0"
            aria-label="New conversation"
            onClick={() => {
              onClear();
              inputRef.current?.focus();
            }}
          >
            New<span className="hidden sm:inline"> conversation</span>
          </Button>
        )}
      </header>

      {modelOff && (
        <p className="border-b border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900 wrap-anywhere sm:px-6">
          No model key is configured, so questions return the best-matching transcript passages instead of a written
          answer. Add <code className="font-mono">ANTHROPIC_API_KEY</code> or{" "}
          <code className="font-mono">OPENAI_API_KEY</code> to <code className="font-mono">.env</code> and restart to turn
          on answers and insight extraction.
        </p>
      )}

      <div
        ref={scrollRef}
        role="region"
        aria-label="Conversation"
        // Focusable so the keyboard can scroll it.
        tabIndex={0}
        onScroll={(event) => {
          const { scrollHeight, scrollTop, clientHeight } = event.currentTarget;
          followRef.current = scrollHeight - scrollTop - clientHeight < 80;
        }}
        className="min-h-0 flex-1 overflow-y-auto -outline-offset-2"
      >
        <div className="mx-auto flex max-w-3xl flex-col gap-6 px-4 py-6 sm:px-6 sm:py-8">
          {messages.length === 0 ? (
            <EmptyState
              hasMeetings={hasMeetings}
              suggestions={scope ? SUGGESTIONS_ONE : SUGGESTIONS_ALL}
              disabled={busy}
              onPick={(question) => {
                // The suggestion is about to disappear; keep focus in the conversation.
                scrollRef.current?.focus();
                ask(question);
              }}
            />
          ) : (
            messages.map((message) =>
              message.role === "user" ? (
                <div
                  key={message.id}
                  className="max-w-[85%] self-end rounded-2xl rounded-br-md bg-ink px-4 py-2.5 text-sm whitespace-pre-wrap text-white wrap-anywhere"
                >
                  <span className="sr-only">You asked: </span>
                  {message.content}
                </div>
              ) : (
                <Answer key={message.id} message={message} onCitation={onCitation} onRate={onRate} />
              ),
            )
          )}
        </div>
      </div>
      <p role="status" className="sr-only">
        {announce(last)}
      </p>

      <Composer
        inputRef={inputRef}
        enabled={hasMeetings}
        busy={busy}
        canStop={busy && !modelOff}
        onAsk={(question) => {
          ask(question);
          inputRef.current?.focus();
        }}
        onStop={() => {
          onStop();
          inputRef.current?.focus();
        }}
      />
    </main>
  );
}
