"use client";

import { useRef, useState } from "react";
import * as api from "@/lib/api";
import { formatDate, formatDuration } from "@/lib/format";
import type { MeetingSummary } from "@/lib/types";

interface Props {
  meetings: MeetingSummary[] | null;
  loadError: string | null;
  scopeId: string | null;
  onScope: (id: string | null) => void;
  onOpen: (id: string) => void;
  onDelete: (id: string) => Promise<void>;
  onChanged: () => Promise<void>;
}

export function Sidebar({ meetings, loadError, scopeId, onScope, onOpen, onDelete, onChanged }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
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

  const upload = (files: FileList | null) => {
    if (!files?.length) return;
    run("Indexing transcript…", async () => {
      for (const file of Array.from(files)) await api.uploadMeeting(file);
    });
  };

  return (
    <aside className="flex w-72 shrink-0 flex-col border-r border-line bg-white/70">
      <div className="flex items-center gap-2.5 px-5 pt-5 pb-4">
        <div className="grid size-8 place-items-center rounded-lg bg-accent text-sm font-semibold text-white">MI</div>
        <div>
          <h1 className="text-sm font-semibold leading-tight">Meeting Intelligence</h1>
          <p className="text-xs text-muted">Answers that point to the moment</p>
        </div>
      </div>

      <div className="px-3">
        <button
          type="button"
          onClick={() => onScope(null)}
          className={`flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm transition ${
            scopeId === null ? "bg-accent-soft font-medium text-accent" : "hover:bg-black/5"
          }`}
        >
          All meetings
          <span className="text-xs text-muted">{meetings?.length ?? 0}</span>
        </button>
      </div>

      <p className="px-6 pt-4 pb-1.5 text-[11px] font-medium uppercase tracking-wider text-muted">Library</p>
      <nav className="min-h-0 flex-1 space-y-1 overflow-y-auto px-3 pb-3" aria-label="Meetings">
        {loadError && <p className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">{loadError}</p>}
        {meetings?.length === 0 && !loadError && (
          <div className="rounded-lg border border-dashed border-line px-3 py-4 text-center text-xs text-muted">
            <p>No meetings yet.</p>
            <button
              type="button"
              disabled={working !== null}
              onClick={() => run("Loading samples…", api.loadSamples)}
              className="mt-2 rounded-md bg-accent px-3 py-1.5 font-medium text-white hover:opacity-90 disabled:opacity-50"
            >
              Load 3 sample meetings
            </button>
          </div>
        )}
        {meetings?.map((meeting) => (
          <MeetingRow
            key={meeting.id}
            meeting={meeting}
            active={scopeId === meeting.id}
            onScope={() => onScope(scopeId === meeting.id ? null : meeting.id)}
            onOpen={() => onOpen(meeting.id)}
            onDelete={() => run("Deleting…", () => onDelete(meeting.id))}
          />
        ))}
      </nav>

      <div className="border-t border-line p-3">
        {error && <p className="mb-2 rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">{error}</p>}
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          onDragOver={(event) => {
            event.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => {
            event.preventDefault();
            setDragging(false);
            upload(event.dataTransfer.files);
          }}
          disabled={working !== null}
          className={`w-full rounded-lg border border-dashed px-3 py-4 text-center text-xs transition ${
            dragging ? "border-accent bg-accent-soft" : "border-line hover:border-accent hover:bg-accent-soft/40"
          }`}
        >
          <span className="block text-sm font-medium text-ink">{working ?? "Upload a transcript"}</span>
          <span className="mt-0.5 block text-muted">Drop a .txt file or click to browse</span>
          <span className="mt-1 block font-mono text-[10px] text-muted">[00:01:15] Speaker: what they said</span>
        </button>
        <input
          ref={inputRef}
          type="file"
          accept=".txt,text/plain"
          multiple
          hidden
          onChange={(event) => {
            upload(event.target.files);
            event.target.value = "";
          }}
        />
      </div>
    </aside>
  );
}

function MeetingRow({
  meeting,
  active,
  onScope,
  onOpen,
  onDelete,
}: {
  meeting: MeetingSummary;
  active: boolean;
  onScope: () => void;
  onOpen: () => void;
  onDelete: () => void;
}) {
  return (
    <div
      className={`group rounded-lg border px-3 py-2.5 transition ${
        active ? "border-accent bg-accent-soft/60" : "border-transparent hover:bg-black/5"
      }`}
    >
      <button type="button" onClick={onScope} className="block w-full text-left" aria-pressed={active}>
        <span className="line-clamp-2 text-sm font-medium leading-snug">{meeting.title}</span>
        <span className="mt-1 block text-xs text-muted">
          {formatDate(meeting.meeting_date)} · {formatDuration(meeting.duration_seconds)} ·{" "}
          {meeting.participants.length} people
        </span>
      </button>
      <div className="mt-1.5 flex items-center gap-2 text-[11px] text-muted">
        <StatusBadge meeting={meeting} />
        <span className="ml-auto flex gap-2 opacity-0 transition group-hover:opacity-100 group-focus-within:opacity-100">
          <button type="button" onClick={onOpen} className="hover:text-accent">
            Open
          </button>
          <button
            type="button"
            onClick={() => window.confirm(`Delete “${meeting.title}”?`) && onDelete()}
            className="hover:text-rose-600"
          >
            Delete
          </button>
        </span>
      </div>
    </div>
  );
}

function StatusBadge({ meeting }: { meeting: MeetingSummary }) {
  if (meeting.status === "indexed") {
    return (
      <span className="flex items-center gap-1.5">
        <span className="size-2 animate-pulse rounded-full bg-amber-400" />
        Extracting insights…
      </span>
    );
  }
  if (meeting.status === "ready") {
    return (
      <span>
        {meeting.decision_count} decisions · {meeting.action_item_count} actions
      </span>
    );
  }
  return (
    <span title={meeting.status_detail ?? undefined} className="text-amber-700">
      {meeting.status === "insights_skipped" ? "Searchable · no insights" : "Insights failed"}
    </span>
  );
}
