import { createSseParser } from "./sse";
import type { AppConfig, ChatEvent, Citation, MeetingDetail, MeetingSummary } from "./types";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, init);
  } catch {
    throw new ApiError("Cannot reach the backend. Is it running?");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = typeof body?.detail === "string" ? body.detail : `Request failed (${response.status}).`;
    throw new ApiError(detail);
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const getConfig = () => request<AppConfig>("/api/config");
export const listMeetings = () => request<MeetingSummary[]>("/api/meetings");
export const getMeeting = (id: string) => request<MeetingDetail>(`/api/meetings/${id}`);
export const deleteMeeting = (id: string) => request<void>(`/api/meetings/${id}`, { method: "DELETE" });
export const loadSamples = () => request<{ loaded: string[] }>("/api/meetings/samples", { method: "POST" });
export const sendFeedback = (traceId: string, rating: 1 | -1) =>
  request<void>("/api/feedback", json({ trace_id: traceId, rating }));

export function uploadMeeting(file: File) {
  const form = new FormData();
  form.append("file", file);
  return request<{ id: string }>("/api/meetings", { method: "POST", body: form });
}

export async function searchPassages(query: string, meetingId: string | null): Promise<Citation[]> {
  const body = { query, meeting_id: meetingId, top_k: 4 };
  return (await request<{ results: Citation[] }>("/api/search", json(body))).results;
}

export async function streamChat(
  body: { question: string; history: { role: string; content: string }[]; meeting_id: string | null },
  onEvent: (event: ChatEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}/api/chat`, { ...json(body), signal });
  } catch (error) {
    if (signal.aborted) throw error;
    throw new ApiError("Cannot reach the backend. Is it running?");
  }
  if (!response.ok || !response.body) {
    const detail = await response.json().catch(() => null);
    throw new ApiError(typeof detail?.detail === "string" ? detail.detail : `Request failed (${response.status}).`);
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  const parse = createSseParser<ChatEvent>();
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    parse(decoder.decode(value, { stream: true })).forEach(onEvent);
  }
}
