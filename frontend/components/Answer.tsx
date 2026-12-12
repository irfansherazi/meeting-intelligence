"use client";

import { useMemo, useState } from "react";
import { parseAnswer, type Inline } from "@/lib/answer";
import { formatDate } from "@/lib/format";
import type { ChatMessage, Citation } from "@/lib/types";

interface Props {
  message: ChatMessage;
  onCitation: (citation: Citation) => void;
  onRate: (message: ChatMessage, rating: 1 | -1) => void;
}

export function Answer({ message, onCitation, onRate }: Props) {
  const blocks = useMemo(() => parseAnswer(message.content), [message.content]);
  // Number sources in the order the server validated them, which is first-appearance order.
  const numbers = useMemo(
    () => new Map(message.citations.map((citation, index) => [citation.id, index + 1])),
    [message.citations],
  );
  const byId = useMemo(() => new Map(message.citations.map((c) => [c.id, c])), [message.citations]);

  const renderInline = (parts: Inline[]) =>
    parts.map((part, index) => {
      if (part.kind === "text") {
        return part.bold ? <strong key={index}>{part.text}</strong> : <span key={index}>{part.text}</span>;
      }
      const citation = byId.get(part.id);
      // While streaming, citations are not validated yet. Markers the server rejected never get a chip.
      if (!citation) return message.pending ? <PendingChip key={index} /> : null;
      return <Chip key={index} number={numbers.get(part.id) ?? 0} citation={citation} onClick={onCitation} />;
    });

  const waiting = message.pending && !message.content;

  return (
    <article className="max-w-full self-start">
      {message.steps.length > 0 && (
        <ul className="mb-2 space-y-0.5 text-xs text-muted">
          {message.steps.map((step, index) => (
            <li key={index} className="flex items-center gap-1.5">
              <span className="size-1 rounded-full bg-accent" />
              {step}
            </li>
          ))}
        </ul>
      )}

      {waiting && <p className="caret text-sm text-muted">{message.steps.length ? "Reading the passages" : "Thinking"}</p>}

      {message.content && (
        <div className={`space-y-3 text-[15px] leading-relaxed ${message.pending ? "caret" : ""}`}>
          {blocks.map((block, index) =>
            block.kind === "paragraph" ? (
              <p key={index}>{renderInline(block.content)}</p>
            ) : block.ordered ? (
              <ol key={index} className="list-decimal space-y-1.5 pl-5">
                {block.items.map((item, i) => (
                  <li key={i}>{renderInline(item)}</li>
                ))}
              </ol>
            ) : (
              <ul key={index} className="list-disc space-y-1.5 pl-5 marker:text-muted">
                {block.items.map((item, i) => (
                  <li key={i}>{renderInline(item)}</li>
                ))}
              </ul>
            ),
          )}
        </div>
      )}

      {message.passages && <Passages passages={message.passages} onCitation={onCitation} />}

      {message.error && (
        <p className="mt-2 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700" role="alert">
          {message.error}
        </p>
      )}

      {message.citations.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {message.citations.map((citation) => (
            <button
              key={citation.id}
              type="button"
              onClick={() => onCitation(citation)}
              className="flex max-w-xs items-center gap-1.5 rounded-full border border-line bg-white py-1 pr-3 pl-1 text-xs hover:border-accent"
            >
              <span className="grid size-5 shrink-0 place-items-center rounded-full bg-accent-soft font-medium text-accent">
                {numbers.get(citation.id)}
              </span>
              <span className="truncate">{citation.meeting_title}</span>
              <span className="shrink-0 font-mono text-muted">{citation.time}</span>
            </button>
          ))}
        </div>
      )}

      {message.stats && !message.pending && !message.error && message.citations.length === 0 && message.content && (
        <p className="mt-2 text-xs text-amber-700">This answer cites no transcript passage. Treat it with care.</p>
      )}

      {message.stats && <Footer message={message} onRate={onRate} />}
    </article>
  );
}

function Chip({ number, citation, onClick }: { number: number; citation: Citation; onClick: (c: Citation) => void }) {
  return (
    <button
      type="button"
      onClick={() => onClick(citation)}
      title={`${citation.meeting_title} · ${citation.time} · ${citation.speakers.join(", ")}`}
      className="mx-0.5 inline-grid size-[18px] -translate-y-px place-items-center rounded-full bg-accent-soft align-middle text-[11px] font-medium text-accent hover:bg-accent hover:text-white"
    >
      {number}
    </button>
  );
}

function PendingChip() {
  return <span className="mx-0.5 inline-block size-[18px] -translate-y-px animate-pulse rounded-full bg-accent-soft align-middle" />;
}

function Passages({ passages, onCitation }: { passages: Citation[]; onCitation: (c: Citation) => void }) {
  if (passages.length === 0) {
    return <p className="text-sm text-muted">No passage in the transcripts matches that question.</p>;
  }
  return (
    <div className="space-y-2">
      <p className="text-xs text-muted">Best-matching passages</p>
      {passages.map((passage) => (
        <button
          key={passage.id}
          type="button"
          onClick={() => onCitation(passage)}
          className="block w-full rounded-xl border border-line bg-white p-3 text-left hover:border-accent"
        >
          <span className="text-xs font-medium">
            {passage.meeting_title} · {formatDate(passage.meeting_date)}{" "}
            <span className="font-mono text-muted">{passage.time}</span>
          </span>
          <span className="mt-1 line-clamp-4 block whitespace-pre-line text-sm text-muted">{passage.text}</span>
        </button>
      ))}
    </div>
  );
}

function Footer({ message, onRate }: { message: ChatMessage; onRate: Props["onRate"] }) {
  const [open, setOpen] = useState(false);
  const stats = message.stats!;
  return (
    <div className="mt-3 text-xs text-muted">
      <div className="flex items-center gap-3">
        <button type="button" onClick={() => setOpen(!open)} className="hover:text-ink" aria-expanded={open}>
          {(stats.latency_ms / 1000).toFixed(1)}s · {stats.tool_calls.length} lookups ·{" "}
          {(stats.input_tokens + stats.output_tokens).toLocaleString()} tokens {open ? "▴" : "▾"}
        </button>
        <span className="ml-auto flex gap-1">
          {([1, -1] as const).map((rating) => (
            <button
              key={rating}
              type="button"
              onClick={() => onRate(message, rating)}
              aria-label={rating === 1 ? "Good answer" : "Bad answer"}
              aria-pressed={message.rating === rating}
              className={`rounded-md px-1.5 py-0.5 hover:bg-black/5 ${message.rating === rating ? "bg-accent-soft text-accent" : ""}`}
            >
              {rating === 1 ? "👍" : "👎"}
            </button>
          ))}
        </span>
      </div>
      {open && (
        <div className="mt-2 rounded-lg border border-line bg-white p-3 font-mono text-[11px] leading-relaxed">
          <p>
            model {stats.model} · in {stats.input_tokens.toLocaleString()} · out {stats.output_tokens.toLocaleString()} · trace{" "}
            {stats.trace_id.slice(0, 8)}
          </p>
          {stats.tool_calls.map((call, index) => (
            <p key={index} className={call.error ? "text-rose-600" : ""}>
              {index + 1}. {call.name}({JSON.stringify(call.input)}) → {call.error ? "error" : `${call.results} sources`}
            </p>
          ))}
        </div>
      )}
    </div>
  );
}
