"use client";

import { useState } from "react";
import { Button } from "./ui/Button";
import { ConfirmDialog } from "./ui/ConfirmDialog";
import { cx } from "./ui/cx";
import { formatDate, formatDuration } from "@/lib/format";
import type { MeetingSummary } from "@/lib/types";

interface Props {
  meeting: MeetingSummary;
  active: boolean;
  onScope: () => void;
  onOpen: () => void;
  onDelete: () => void;
}

export function MeetingRow({ meeting, active, onScope, onOpen, onDelete }: Props) {
  const [confirming, setConfirming] = useState(false);
  return (
    <li
      className={cx(
        "rounded-lg border px-3 py-2.5 transition",
        active ? "border-accent bg-accent-soft/60" : "border-transparent hover:bg-black/5",
      )}
    >
      <button type="button" onClick={onScope} className="block w-full rounded text-left" aria-pressed={active}>
        <span className="line-clamp-2 text-sm font-medium leading-snug">{meeting.title}</span>
        <span className="mt-1 block text-xs text-muted">
          {formatDate(meeting.meeting_date)} · {formatDuration(meeting.duration_seconds)} ·{" "}
          {meeting.participants.length} people
        </span>
      </button>
      <div className="mt-1 flex flex-wrap items-center gap-x-2 text-xs text-muted">
        <StatusBadge meeting={meeting} />
        <span className="-mr-2 ml-auto flex">
          <Button variant="ghost" size="sm" onClick={onOpen} aria-label={`Open ${meeting.title}`}>
            Open
          </Button>
          <Button variant="ghost" size="sm" onClick={() => setConfirming(true)} aria-label={`Delete ${meeting.title}`}>
            Delete
          </Button>
        </span>
      </div>
      {confirming && (
        <ConfirmDialog
          title="Delete this meeting?"
          description={`“${meeting.title}” and its insights will be removed from the library. This cannot be undone.`}
          confirmLabel="Delete meeting"
          onCancel={() => setConfirming(false)}
          onConfirm={() => {
            setConfirming(false);
            onDelete();
          }}
        />
      )}
    </li>
  );
}

function StatusBadge({ meeting }: { meeting: MeetingSummary }) {
  if (meeting.status === "indexed") {
    return (
      <span className="flex items-center gap-1.5">
        <span aria-hidden className="size-2 animate-pulse rounded-full bg-amber-500" />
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
    <span title={meeting.status_detail ?? undefined} className="text-amber-800">
      {meeting.status === "insights_skipped" ? "Searchable · no insights" : "Insights failed"}
    </span>
  );
}
