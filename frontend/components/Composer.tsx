"use client";

import { useState, type Ref } from "react";
import { Button } from "./ui/Button";

interface Props {
  inputRef: Ref<HTMLTextAreaElement>;
  enabled: boolean;
  busy: boolean;
  canStop: boolean;
  onAsk: (question: string) => void;
  onStop: () => void;
}

export function Composer({ inputRef, enabled, busy, canStop, onAsk, onStop }: Props) {
  const [draft, setDraft] = useState("");

  const submit = () => {
    if (!draft.trim() || busy) return;
    onAsk(draft);
    setDraft("");
  };

  return (
    <div className="border-t border-line bg-white/60 px-3 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:px-6 sm:pt-4">
      <form
        className="mx-auto flex max-w-3xl items-end gap-2 rounded-2xl border border-line bg-white px-3 py-2 shadow-sm focus-within:border-accent focus-within:ring-1 focus-within:ring-accent"
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
      >
        <textarea
          ref={inputRef}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            // Enter also confirms a word in Japanese, Chinese and Korean input; that must not send.
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              submit();
            }
          }}
          rows={1}
          maxLength={2000}
          disabled={!enabled}
          placeholder={enabled ? "Ask about your meetings…" : "Upload a transcript to start"}
          aria-label="Question"
          aria-describedby="composer-hint"
          // 16px on phones: iOS zooms the page when a smaller field gets focus.
          className="max-h-40 min-h-9 min-w-0 flex-1 resize-none bg-transparent px-1 py-1.5 text-base pointer-coarse:min-h-11 pointer-coarse:py-2.5 outline-none placeholder:text-muted sm:text-sm [field-sizing:content]"
        />
        {canStop ? (
          <Button onClick={onStop}>Stop</Button>
        ) : (
          <Button type="submit" variant="primary" disabled={!draft.trim() || busy}>
            Ask
          </Button>
        )}
      </form>
      <p id="composer-hint" className="mx-auto mt-1.5 max-w-3xl px-1 text-xs text-muted">
        Answers come only from the uploaded transcripts. Select a numbered source to see the moment it was said.
      </p>
    </div>
  );
}
