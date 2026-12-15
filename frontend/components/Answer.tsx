"use client";

import { useMemo, useState } from "react";
import { CardButton } from "./ui/CardButton";
import { cx } from "./ui/cx";
import { Notice } from "./ui/Notice";
import { NumberBadge } from "./ui/NumberBadge";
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
    <article aria-label="Answer" aria-busy={message.pending} className="w-full min-w-0 self-start">
      {message.steps.length > 0 && (
        <ul className="mb-2 space-y-0.5 text-xs text-muted">
          {message.steps.map((step, index) => (
            <li key={index} className="flex items-center gap-1.5">
              <span aria-hidden className="size-1 shrink-0 rounded-full bg-accent" />
              {step}
            </li>
          ))}
        </ul>
      )}

      {waiting && <p className="caret text-sm text-muted">{message.steps.length ? "Reading the passages" : "Thinking"}</p>}

      {message.content && (
        <div className={cx("space-y-3 text-[15px] leading-relaxed wrap-anywhere", message.pending && "caret")}>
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
        <Notice tone="error" className="mt-2">
          {message.error}
        </Notice>
      )}

      {message.citations.length > 0 && (
        <ul aria-label="Sources" className="mt-3 flex flex-wrap gap-1.5">
          {message.citations.map((citation, index) => (
            <li key={citation.id} className="max-w-full min-w-0 sm:max-w-xs">
              <button
                type="button"
                onClick={() => onCitation(citation)}
                className="flex min-h-7 w-full items-center gap-1.5 rounded-full border border-line bg-white py-1 pr-3 pl-1 text-xs hover:border-accent pointer-coarse:min-h-10"
              >
                <NumberBadge>{index + 1}</NumberBadge>
                <span className="truncate">{citation.meeting_title}</span>
                <span className="shrink-0 font-mono text-muted">{citation.time}</span>
              </button>
            </li>
          ))}
        </ul>
      )}

      {message.stats && !message.pending && !message.error && message.citations.length === 0 && message.content && (
        <p className="mt-2 text-xs text-amber-800">This answer cites no transcript passage. Treat it with care.</p>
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
      aria-label={`Source ${number}: ${citation.meeting_title} at ${citation.time}`}
      // The transparent ring around the number makes the target 24px without spreading the text apart.
      className="relative mx-0.5 inline-grid size-[18px] -translate-y-px place-items-center rounded-full bg-accent-soft align-middle text-xs font-medium text-accent before:absolute before:-inset-[3px] before:rounded-full hover:bg-accent hover:text-white pointer-coarse:size-6"
    >
      {number}
    </button>
  );
}

function PendingChip() {
  return <span aria-hidden className="mx-0.5 inline-block size-[18px] -translate-y-px animate-pulse rounded-full bg-accent-soft align-middle" />;
}

function Passages({ passages, onCitation }: { passages: Citation[]; onCitation: (c: Citation) => void }) {
  if (passages.length === 0) {
    return <p className="text-sm text-muted">No passage in the transcripts matches that question.</p>;
  }
  return (
    <div className="space-y-2">
      <p className="text-xs text-muted">Best-matching passages</p>
      {passages.map((passage) => (
        <CardButton key={passage.id} onClick={() => onCitation(passage)}>
          <span className="text-xs font-medium">
            {passage.meeting_title} · {formatDate(passage.meeting_date)}{" "}
            <span className="font-mono text-muted">{passage.time}</span>
          </span>
          <span className="mt-1 line-clamp-4 whitespace-pre-line text-muted">{passage.text}</span>
        </CardButton>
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
        <button type="button" onClick={() => setOpen(!open)} className="min-h-7 rounded text-left hover:text-ink pointer-coarse:min-h-10" aria-expanded={open}>
          {(stats.latency_ms / 1000).toFixed(1)}s · {stats.tool_calls.length} {stats.tool_calls.length === 1 ? "lookup" : "lookups"} ·{" "}
          {(stats.input_tokens + stats.output_tokens).toLocaleString()} tokens <span aria-hidden>{open ? "▴" : "▾"}</span>
        </button>
        <span className="ml-auto flex gap-1">
          {([1, -1] as const).map((rating) => (
            <button
              key={rating}
              type="button"
              onClick={() => onRate(message, rating)}
              aria-label={rating === 1 ? "Good answer" : "Bad answer"}
              aria-pressed={message.rating === rating}
              className={cx(
                "grid size-7 place-items-center rounded-md hover:bg-black/5 pointer-coarse:size-10",
                message.rating === rating && "bg-accent-soft ring-1 ring-accent",
              )}
            >
              {rating === 1 ? "👍" : "👎"}
            </button>
          ))}
        </span>
      </div>
      {open && (
        <div className="mt-2 rounded-lg border border-line bg-white p-3 font-mono leading-relaxed wrap-anywhere">
          <p>
            model {stats.model} · in {stats.input_tokens.toLocaleString()} · out {stats.output_tokens.toLocaleString()} · trace{" "}
            {stats.trace_id.slice(0, 8)}
          </p>
          {stats.tool_calls.map((call, index) => (
            <p key={index} className={call.error ? "text-rose-700" : undefined}>
              {index + 1}. {call.name}({JSON.stringify(call.input)}) → {call.error ? "error" : `${call.results} sources`}
            </p>
          ))}
        </div>
      )}
    </div>
  );
}
