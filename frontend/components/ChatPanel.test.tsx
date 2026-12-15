import { createEvent, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { answer, expectAccessible } from "@/test/helpers";
import { announce, ChatPanel } from "./ChatPanel";

const config = { llm_configured: true, llm_provider: "openai", chat_model: "m", embedding_model: "e" };

function setup(over: Partial<React.ComponentProps<typeof ChatPanel>> = {}) {
  const props = {
    config,
    scope: null,
    hasMeetings: true,
    messages: [],
    busy: false,
    onAsk: vi.fn(),
    onStop: vi.fn(),
    onClear: vi.fn(),
    onCitation: vi.fn(),
    onRate: vi.fn(),
    ...over,
  };
  render(<ChatPanel {...props} />);
  return { props, user: userEvent.setup(), input: screen.getByRole("textbox", { name: "Question" }) };
}

describe("ChatPanel", () => {
  it("sends on Enter, adds a line on Shift+Enter, and keeps focus in the field", async () => {
    const { props, user, input } = setup();
    await user.type(input, "Who owns{Shift>}{Enter}{/Shift}the budget?{Enter}");
    expect(props.onAsk).toHaveBeenCalledExactlyOnceWith("Who owns\nthe budget?");
    expect(input).toHaveValue("");
    expect(input).toHaveFocus();
    await expectAccessible();
  });

  it("does not send while an input method is composing a word", async () => {
    const { props, user, input } = setup();
    await user.type(input, "会議");
    fireEvent(input, createEvent.keyDown(input, { key: "Enter", isComposing: true }));
    expect(props.onAsk).not.toHaveBeenCalled();
  });

  it("does not send an empty question", async () => {
    const { props, user, input } = setup();
    await user.type(input, "   {Enter}");
    expect(props.onAsk).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Ask" })).toBeDisabled();
  });

  it("asks a suggestion and keeps focus in the conversation", async () => {
    const { props, user } = setup();
    await user.click(screen.getByRole("button", { name: "What decisions have been made so far?" }));
    expect(props.onAsk).toHaveBeenCalledWith("What decisions have been made so far?");
    expect(screen.getByRole("region", { name: "Conversation" })).toHaveFocus();
  });

  it("offers Stop while an answer streams", async () => {
    const { props, user } = setup({ busy: true, messages: [answer({ pending: true, content: "The" })] });
    await user.click(screen.getByRole("button", { name: "Stop" }));
    expect(props.onStop).toHaveBeenCalledOnce();
  });

  it("is disabled with guidance until there is a meeting", () => {
    const { input } = setup({ hasMeetings: false });
    expect(input).toBeDisabled();
    expect(screen.getByText(/Upload a transcript with speaker names/)).toBeInTheDocument();
  });
});

describe("announce", () => {
  it("gives progress while streaming and the whole answer once it is done", () => {
    expect(announce(answer({ pending: true, content: "The bud" }))).toBe("Searched transcripts");
    expect(announce(answer())).toBe("The budget is $180k.\n1 source.");
  });

  it("stays silent for errors, which are announced as alerts", () => {
    expect(announce(answer({ error: "Nope" }))).toBe("");
  });
});
