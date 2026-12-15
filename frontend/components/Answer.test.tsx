import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { answer, citation, expectAccessible } from "@/test/helpers";
import { Answer } from "./Answer";

const setup = (message = answer()) => {
  const onCitation = vi.fn();
  const onRate = vi.fn();
  render(<Answer message={message} onCitation={onCitation} onRate={onRate} />);
  return { onCitation, onRate, user: userEvent.setup() };
};

describe("Answer", () => {
  it("opens the cited passage from the text and from the source list", async () => {
    const { onCitation, user } = setup();
    await user.click(screen.getByRole("button", { name: "Source 1: Client Discovery at 01:00" }));
    await user.click(within(screen.getByRole("list", { name: "Sources" })).getByRole("button"));
    expect(onCitation.mock.calls).toEqual([[citation()], [citation()]]);
    await expectAccessible();
  });

  it("never shows a chip for a citation the server rejected", () => {
    setup(answer({ content: "True [c1]. Invented [c999]." }));
    expect(screen.getAllByRole("button", { name: /^Source \d/ })).toHaveLength(1);
    expect(screen.queryByText(/c999/)).not.toBeInTheDocument();
  });

  it("warns when an answer cites nothing", () => {
    setup(answer({ content: "Probably fine.", citations: [] }));
    expect(screen.getByText(/cites no transcript passage/)).toBeInTheDocument();
  });

  it("renders HTML in an answer as text", () => {
    setup(answer({ content: "<img src=x onerror=alert(1)>" }));
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(screen.getByText("<img src=x onerror=alert(1)>")).toBeInTheDocument();
  });

  it("records a rating and exposes it as pressed", async () => {
    const { onRate, user } = setup(answer({ rating: 1 }));
    expect(screen.getByRole("button", { name: "Good answer" })).toHaveAttribute("aria-pressed", "true");
    await user.click(screen.getByRole("button", { name: "Bad answer" }));
    expect(onRate).toHaveBeenCalledWith(expect.objectContaining({ id: "a1" }), -1);
  });

  it("shows how the answer was produced on demand", async () => {
    const { user } = setup();
    const toggle = screen.getByRole("button", { name: /1 lookup / });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText(/search_transcripts/)).toHaveTextContent("6 sources");
  });

  it("announces an error and lists passages when there is no model", async () => {
    setup(answer({ content: "", citations: [], stats: undefined, error: "Rate limited.", passages: [citation()] }));
    expect(screen.getByRole("alert")).toHaveTextContent("Rate limited.");
    expect(screen.getByRole("button", { name: /Client Discovery/ })).toBeInTheDocument();
  });
});
