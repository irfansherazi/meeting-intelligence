import { CardButton } from "./ui/CardButton";
import { Notice } from "./ui/Notice";
import { SectionLabel } from "./ui/SectionLabel";
import { formatTime } from "@/lib/format";
import type { Insight, MeetingDetail } from "@/lib/types";

interface Props {
  meeting: MeetingDetail;
  onJump: (insight: Insight) => void;
}

export function InsightsView({ meeting, onJump }: Props) {
  return (
    <div className="space-y-6 p-4 sm:p-5">
      {meeting.status !== "ready" && (
        <Notice tone="warning">
          {meeting.status === "indexed"
            ? "Insights are still being extracted. The transcript is already searchable."
            : (meeting.status_detail ?? "Insights are not available for this meeting.")}
        </Notice>
      )}
      {meeting.summary && (
        <section>
          <SectionLabel as="h3" className="mb-2">
            Summary
          </SectionLabel>
          <p className="text-sm leading-relaxed">{meeting.summary}</p>
          <ul aria-label="Topics" className="mt-2 flex flex-wrap gap-1.5">
            {meeting.topics.map((topic) => (
              <li key={topic} className="rounded-full bg-black/5 px-2 py-0.5 text-xs">
                {topic}
              </li>
            ))}
          </ul>
        </section>
      )}
      <InsightList title="Decisions" items={meeting.insights.filter((i) => i.kind === "decision")} onJump={onJump} />
      <InsightList title="Action items" items={meeting.insights.filter((i) => i.kind === "action_item")} onJump={onJump} />
    </div>
  );
}

function InsightList({ title, items, onJump }: { title: string; items: Insight[]; onJump: Props["onJump"] }) {
  if (items.length === 0) return null;
  return (
    <section>
      <SectionLabel as="h3" className="mb-2">
        {title}
      </SectionLabel>
      <ul className="space-y-1.5">
        {items.map((insight) => (
          <li key={insight.id}>
            <CardButton onClick={() => onJump(insight)} className="flex gap-3">
              <span className="mt-0.5 shrink-0 font-mono text-xs text-accent">{formatTime(insight.start_seconds)}</span>
              <span className="min-w-0">
                {insight.text}
                {(insight.owner || insight.due) && (
                  <span className="mt-0.5 block text-xs text-muted">
                    {[insight.owner, insight.due && `due ${insight.due}`].filter(Boolean).join(" · ")}
                  </span>
                )}
              </span>
            </CardButton>
          </li>
        ))}
      </ul>
    </section>
  );
}
