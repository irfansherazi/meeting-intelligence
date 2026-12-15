"use client";

import { useRef, useState } from "react";
import { MeetingRow } from "./MeetingRow";
import { UploadDropzone } from "./UploadDropzone";
import { Button } from "./ui/Button";
import { cx } from "./ui/cx";
import { Notice } from "./ui/Notice";
import { SectionLabel } from "./ui/SectionLabel";
import * as api from "@/lib/api";
import type { MeetingSummary } from "@/lib/types";

interface Props {
  meetings: MeetingSummary[] | null;
  loadError: string | null;
  scopeId: string | null;
  onScope: (id: string | null) => void;
  onOpen: (id: string) => void;
  onDelete: (id: string) => Promise<void>;
  onChanged: () => Promise<void>;
  /** Set when the sidebar is shown as a drawer, which needs a close button. */
  onClose?: () => void;
}

export function Sidebar({ meetings, loadError, scopeId, onScope, onOpen, onDelete, onChanged, onClose }: Props) {
  const libraryRef = useRef<HTMLHeadingElement>(null);
  const [working, setWorking] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const run = async (label: string, action: () => Promise<unknown>) => {
    setWorking(label);
    setError(null);
    try {
      await action();
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setWorking(null);
    }
  };

  const upload = (files: File[]) =>
    run("Indexing transcript…", async () => {
      for (const file of files) await api.uploadMeeting(file);
    });

  // The control that had focus disappears after these actions, so move focus somewhere that stays.
  const runThenFocusLibrary = async (label: string, action: () => Promise<unknown>) => {
    await run(label, action);
    libraryRef.current?.focus();
  };

  return (
    <>
      <div className="flex items-center gap-2.5 px-5 pt-5 pb-4">
        <div aria-hidden className="grid size-8 place-items-center rounded-lg bg-accent text-sm font-semibold text-white">
          MI
        </div>
        <div>
          <p className="text-sm font-semibold leading-tight">Meeting Intelligence</p>
          <p className="text-xs text-muted">Answers that point to the moment</p>
        </div>
        {onClose && (
          <Button variant="ghost" size="icon" aria-label="Close meeting library" onClick={onClose} className="ml-auto">
            ×
          </Button>
        )}
      </div>

      <div className="px-3">
        <button
          type="button"
          onClick={() => onScope(null)}
          aria-pressed={scopeId === null}
          className={cx(
            "flex min-h-9 w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm transition pointer-coarse:min-h-11",
            scopeId === null ? "bg-accent-soft font-medium text-accent" : "hover:bg-black/5",
          )}
        >
          All meetings
          <span className={cx("text-xs", scopeId !== null && "text-muted")}>{meetings?.length ?? 0}</span>
        </button>
      </div>

      <SectionLabel as="h2" ref={libraryRef} tabIndex={-1} id="library-heading" className="mx-6 mt-4 mb-1.5">
        Library
      </SectionLabel>
      <div className="min-h-0 flex-1 overflow-y-auto px-3 pt-1 pb-3">
        {loadError && <Notice tone="error">{loadError}</Notice>}
        {meetings?.length === 0 && !loadError && (
          <div className="rounded-lg border border-dashed border-line px-3 py-4 text-center text-xs text-muted">
            <p>No meetings yet.</p>
            <Button
              variant="primary"
              size="sm"
              disabled={working !== null}
              onClick={() => runThenFocusLibrary("Loading samples…", api.loadSamples)}
              className="mt-2"
            >
              Load 3 sample meetings
            </Button>
          </div>
        )}
        {meetings && meetings.length > 0 && (
          <ul aria-labelledby="library-heading" className="space-y-1">
            {meetings.map((meeting) => (
              <MeetingRow
                key={meeting.id}
                meeting={meeting}
                active={scopeId === meeting.id}
                onScope={() => onScope(scopeId === meeting.id ? null : meeting.id)}
                onOpen={() => onOpen(meeting.id)}
                onDelete={() => runThenFocusLibrary("Deleting…", () => onDelete(meeting.id))}
              />
            ))}
          </ul>
        )}
      </div>

      <div className="border-t border-line p-3">
        {error && (
          <Notice tone="error" className="mb-2">
            {error}
          </Notice>
        )}
        <UploadDropzone working={working} onFiles={upload} />
        <p role="status" className="sr-only">
          {working}
        </p>
      </div>
    </>
  );
}
