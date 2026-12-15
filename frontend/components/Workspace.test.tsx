import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "@/lib/api";
import { answer, citation, detail, expectAccessible, meeting, setViewport } from "@/test/helpers";
import { Workspace } from "./Workspace";

vi.mock("@/lib/api");

const chip = { name: "Source 1: Client Discovery at 01:00" };

beforeEach(() => {
  vi.mocked(api.getConfig).mockResolvedValue({
    llm_configured: true,
    llm_provider: "openai",
    chat_model: "m",
    embedding_model: "e",
  });
  vi.mocked(api.listMeetings).mockResolvedValue([meeting(), meeting({ id: "m2", title: "Sprint Review" })]);
  vi.mocked(api.getMeeting).mockResolvedValue(detail());
  vi.mocked(api.deleteMeeting).mockResolvedValue(undefined);
  vi.mocked(api.streamChat).mockImplementation(async (_body, onEvent) => {
    onEvent({ type: "status", message: "Searched transcripts" });
    onEvent({ type: "token", text: "The budget is $180k [c1]." });
    onEvent({ type: "citations", citations: [citation()], invalid: [] });
    onEvent({ type: "done", ...answer().stats! });
  });
});

async function setup(width = 1440) {
  setViewport(width);
  const user = userEvent.setup();
  render(<Workspace />);
  await waitFor(() => expect(screen.getByRole("textbox", { name: "Question" })).toBeEnabled());
  return user;
}

describe("Workspace on a wide screen", () => {
  it("goes from a question to the quoted line in the transcript, and back", async () => {
    const user = await setup();
    await user.type(screen.getByRole("textbox", { name: "Question" }), "What is the budget?{Enter}");
    await user.click(await screen.findByRole("button", chip));

    const panel = screen.getByRole("complementary", { name: "Source" });
    const quoted = (await within(panel).findByText("The budget is 180 thousand.")).closest("li");
    expect(quoted).toHaveFocus();
    // The passage covers 01:00 up to, but not including, 02:00.
    expect([...panel.querySelectorAll("mark")].map((m) => m.textContent)).toEqual([
      "The budget is 180 thousand.",
      "Then we use SMS only.",
    ]);
    await expectAccessible();

    await user.click(within(panel).getByRole("button", { name: "Close source panel" }));
    expect(screen.queryByRole("complementary", { name: "Source" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", chip)).toHaveFocus();
  });

  it("limits questions to the selected meeting", async () => {
    const user = await setup();
    await user.click(screen.getByRole("button", { name: /^Sprint Review/ }));
    await user.type(screen.getByRole("textbox", { name: "Question" }), "What was decided?{Enter}");
    expect(vi.mocked(api.streamChat).mock.calls[0][0]).toMatchObject({ meeting_id: "m2" });
  });

  it("jumps from an insight to its moment, and keeps focus on the tab when only switching tabs", async () => {
    const user = await setup();
    await user.click(screen.getByRole("button", { name: "Open Client Discovery" }));
    const panel = screen.getByRole("complementary", { name: "Source" });
    await user.click(await within(panel).findByRole("button", { name: /Use SMS only/ }));
    expect((await within(panel).findByText("Then we use SMS only.")).closest("li")).toHaveFocus();

    await user.click(within(panel).getByRole("tab", { name: "Insights (2)" }));
    await user.keyboard("{ArrowLeft}");
    expect(within(panel).getByRole("tab", { name: "Transcript" })).toHaveFocus();
  });

  it("deletes only after confirmation", async () => {
    const user = await setup();
    await user.click(screen.getByRole("button", { name: "Delete Client Discovery" }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(api.deleteMeeting).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Delete Client Discovery" }));
    vi.mocked(api.listMeetings).mockResolvedValue([meeting({ id: "m2", title: "Sprint Review" })]);
    await user.click(screen.getByRole("button", { name: "Delete meeting" }));
    expect(api.deleteMeeting).toHaveBeenCalledExactlyOnceWith("m1");
    await waitFor(() => expect(screen.getByRole("heading", { name: "Library" })).toHaveFocus());
    expect(screen.queryByText("Client Discovery")).not.toBeInTheDocument();
  });

  it("reports a failed upload", async () => {
    vi.mocked(api.uploadMeeting).mockRejectedValue(new Error("No utterances found."));
    const user = await setup();
    await user.upload(screen.getByLabelText("Transcript files"), new File(["x"], "bad.txt", { type: "text/plain" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("No utterances found.");
  });
});

describe("Workspace on a phone", () => {
  it("keeps the library in a drawer that closes once a meeting is picked", async () => {
    const user = await setup(375);
    expect(screen.queryByText("Sprint Review")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Open meeting library" }));
    const drawer = screen.getByRole("dialog", { name: "Meeting library" });
    await expectAccessible(drawer);
    await user.click(within(drawer).getByRole("button", { name: /^Sprint Review/ }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByText(/Sprint Review · /)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Open meeting library" })).toHaveFocus();
  });

  it("opens a source as a drawer and returns to the citation", async () => {
    const user = await setup(375);
    await user.type(screen.getByRole("textbox", { name: "Question" }), "What is the budget?{Enter}");
    await user.click(await screen.findByRole("button", chip));
    const drawer = screen.getByRole("dialog", { name: "Source" });
    expect((await within(drawer).findByText("The budget is 180 thousand.")).closest("li")).toHaveFocus();
    await user.click(within(drawer).getByRole("button", { name: "Close source panel" }));
    expect(screen.getByRole("button", chip)).toHaveFocus();
  });
});
