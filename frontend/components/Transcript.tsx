import type { Ref } from "react";
import { cx } from "./ui/cx";
import { formatTime, initials, speakerStyle } from "@/lib/format";
import type { SourceTarget, Utterance } from "@/lib/types";

interface Props {
  utterances: Utterance[];
  target: SourceTarget;
  /** Attached to the first highlighted line, so the panel can scroll to it and focus it. */
  highlightRef: Ref<HTMLLIElement>;
}

/** A chunk ends where the next one starts, so the end is exclusive unless the range is a single moment. */
export function isInRange(utterance: Utterance, target: Pick<SourceTarget, "startSeconds" | "endSeconds">): boolean {
  if (target.startSeconds === undefined) return false;
  const start = utterance.start_seconds;
  const end = target.endSeconds ?? target.startSeconds;
  return start >= target.startSeconds && (start < end || start === target.startSeconds);
}

export function Transcript({ utterances, target, highlightRef }: Props) {
  const firstIndex = utterances.findIndex((utterance) => isInRange(utterance, target));
  return (
    <ol className="py-2">
      {utterances.map((utterance, index) => {
        const highlighted = isInRange(utterance, target);
        return (
          <li
            key={`${utterance.idx}-${highlighted ? target.nonce : 0}`}
            ref={index === firstIndex ? highlightRef : undefined}
            tabIndex={index === firstIndex ? -1 : undefined}
            className={cx("flex gap-3 px-4 py-2 outline-none sm:px-5", highlighted && "utterance-highlight")}
          >
            <span
              aria-hidden
              className={cx(
                "mt-0.5 grid size-7 shrink-0 place-items-center rounded-full text-[10px] font-semibold",
                speakerStyle(utterance.speaker),
              )}
            >
              {initials(utterance.speaker)}
            </span>
            <div className="min-w-0">
              <p className="text-xs">
                <span className="font-medium">{utterance.speaker}</span>{" "}
                <span className="font-mono text-muted">{formatTime(utterance.start_seconds)}</span>
              </p>
              <p className="text-sm leading-relaxed wrap-anywhere">
                {highlighted ? <mark className="bg-transparent text-inherit">{utterance.text}</mark> : utterance.text}
              </p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
