export type MeetingStatus = "indexed" | "ready" | "insights_failed" | "insights_skipped";

export interface MeetingSummary {
  id: string;
  title: string;
  meeting_date: string | null;
  participants: string[];
  duration_seconds: number;
  summary: string | null;
  topics: string[];
  status: MeetingStatus;
  status_detail: string | null;
  decision_count: number;
  action_item_count: number;
}

export interface Utterance {
  idx: number;
  speaker: string;
  start_seconds: number;
  text: string;
}

export interface Insight {
  id: number;
  kind: "decision" | "action_item";
  text: string;
  owner: string | null;
  due: string | null;
  start_seconds: number;
}

export interface MeetingDetail extends Omit<MeetingSummary, "decision_count" | "action_item_count"> {
  utterances: Utterance[];
  insights: Insight[];
}

export interface Citation {
  id: string;
  meeting_id: string;
  meeting_title: string;
  meeting_date: string | null;
  start_seconds: number;
  end_seconds: number;
  time: string;
  speakers: string[];
  text: string;
}

export interface ToolCallInfo {
  name: string;
  input: Record<string, unknown>;
  results: number;
  error: boolean;
}

export interface TurnStats {
  trace_id: string;
  model: string;
  tool_calls: ToolCallInfo[];
  input_tokens: number;
  output_tokens: number;
  latency_ms: number;
}

export type ChatEvent =
  | { type: "token"; text: string }
  | { type: "reset" }
  | { type: "status"; message: string }
  | { type: "citations"; citations: Citation[]; invalid: string[] }
  | ({ type: "done" } & TurnStats)
  | { type: "error"; message: string };

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  steps: string[];
  citations: Citation[];
  /** Passage-only results shown when no model is configured. */
  passages?: Citation[];
  stats?: TurnStats;
  error?: string;
  pending: boolean;
  rating?: 1 | -1;
}

export interface AppConfig {
  llm_configured: boolean;
  llm_provider: string | null;
  chat_model: string | null;
  embedding_model: string;
}

export type SourceTab = "transcript" | "insights";

/** Where the source panel should open and what it should highlight. */
export interface SourceTarget {
  meetingId: string;
  startSeconds?: number;
  endSeconds?: number;
  tab?: SourceTab;
  /** Changes on every request so repeated clicks on the same citation re-scroll. */
  nonce: number;
}
