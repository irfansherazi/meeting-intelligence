import axe from "axe-core";
import { expect } from "vitest";
import type { ChatMessage, Citation, MeetingDetail, MeetingSummary } from "@/lib/types";

/** Answer `(min-width: Nrem)` queries as a window of this width would. Call before rendering. */
export function setViewport(width: number) {
  window.matchMedia = (query: string) => {
    const min = /min-width:\s*([\d.]+)rem/.exec(query);
    return {
      matches: min ? width >= Number(min[1]) * 16 : false,
      media: query,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    } as unknown as MediaQueryList;
  };
}

/**
 * Fail with readable messages when axe finds a violation. Contrast needs real rendering, so it is off here.
 * The landmark rule only makes sense for a whole page, so it is off for components rendered alone.
 */
export async function expectAccessible(root: Element = document.body) {
  const isPage = root.querySelector("main") !== null;
  const { violations } = await axe.run(root, {
    rules: { "color-contrast": { enabled: false }, region: { enabled: isPage } },
  });
  expect(violations.map((v) => `${v.id}: ${v.help} (${v.nodes.map((n) => n.html).join(" | ")})`)).toEqual([]);
}

export const meeting = (over: Partial<MeetingSummary> = {}): MeetingSummary => ({
  id: "m1",
  title: "Client Discovery",
  meeting_date: "2026-10-06",
  participants: ["Priya Nair", "Daniel Okafor"],
  duration_seconds: 720,
  summary: "They agreed the pilot scope.",
  topics: ["Pilot"],
  status: "ready",
  status_detail: null,
  decision_count: 1,
  action_item_count: 1,
  ...over,
});

export const detail = (over: Partial<MeetingDetail> = {}): MeetingDetail => ({
  ...meeting(),
  utterances: [
    { idx: 0, speaker: "Priya Nair", start_seconds: 0, text: "Welcome everyone." },
    { idx: 1, speaker: "Daniel Okafor", start_seconds: 60, text: "The budget is 180 thousand." },
    { idx: 2, speaker: "Priya Nair", start_seconds: 90, text: "Then we use SMS only." },
    { idx: 3, speaker: "Daniel Okafor", start_seconds: 120, text: "Agreed." },
  ],
  insights: [
    { id: 1, kind: "decision", text: "Use SMS only.", owner: null, due: null, start_seconds: 90 },
    { id: 2, kind: "action_item", text: "Send the leaflet.", owner: "Daniel Okafor", due: "Friday", start_seconds: 120 },
  ],
  ...over,
});

export const citation = (over: Partial<Citation> = {}): Citation => ({
  id: "c1",
  meeting_id: "m1",
  meeting_title: "Client Discovery",
  meeting_date: "2026-10-06",
  start_seconds: 60,
  end_seconds: 120,
  time: "01:00",
  speakers: ["Daniel Okafor"],
  text: "[01:00] Daniel Okafor: The budget is 180 thousand.",
  ...over,
});

export const answer = (over: Partial<ChatMessage> = {}): ChatMessage => ({
  id: "a1",
  role: "assistant",
  content: "The budget is **$180k** [c1].",
  steps: ["Searched transcripts"],
  citations: [citation()],
  pending: false,
  stats: {
    trace_id: "trace-123456",
    model: "test-model",
    tool_calls: [{ name: "search_transcripts", input: { query: "budget" }, results: 6, error: false }],
    input_tokens: 1000,
    output_tokens: 50,
    latency_ms: 2500,
  },
  ...over,
});
