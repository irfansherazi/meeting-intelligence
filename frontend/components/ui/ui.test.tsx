import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { expectAccessible } from "@/test/helpers";
import { Button } from "./Button";
import { ConfirmDialog } from "./ConfirmDialog";
import { Notice } from "./Notice";
import { ResponsivePanel } from "./ResponsivePanel";
import { TabPanel, Tabs } from "./Tabs";

describe("Button", () => {
  it("does not submit a surrounding form unless asked to", async () => {
    const onSubmit = vi.fn((event: React.FormEvent) => event.preventDefault());
    render(
      <form onSubmit={onSubmit}>
        <Button>Plain</Button>
        <Button type="submit">Send</Button>
      </form>,
    );
    await userEvent.click(screen.getByRole("button", { name: "Plain" }));
    expect(onSubmit).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(onSubmit).toHaveBeenCalledOnce();
  });
});

describe("Notice", () => {
  it("announces errors but not warnings", () => {
    render(
      <>
        <Notice tone="error">Broken</Notice>
        <Notice tone="warning">Careful</Notice>
      </>,
    );
    expect(screen.getAllByRole("alert").map((n) => n.textContent)).toEqual(["Broken"]);
  });
});

describe("Tabs", () => {
  function Example() {
    const [tab, setTab] = useState<"one" | "two" | "three">("one");
    const tabs = [
      { id: "one", label: "One" },
      { id: "two", label: "Two" },
      { id: "three", label: "Three" },
    ] as const;
    return (
      <>
        <Tabs label="Example" idPrefix="t" tabs={tabs} value={tab} onChange={setTab} />
        <TabPanel idPrefix="t" id={tab}>
          Panel {tab}
        </TabPanel>
      </>
    );
  }

  it("moves with the arrow keys, Home and End, and wraps around", async () => {
    const user = userEvent.setup();
    render(<Example />);
    await user.tab();
    expect(screen.getByRole("tab", { name: "One" })).toHaveFocus();
    for (const [key, name] of [
      ["{ArrowLeft}", "Three"],
      ["{ArrowRight}", "One"],
      ["{ArrowRight}", "Two"],
      ["{End}", "Three"],
      ["{Home}", "One"],
    ]) {
      await user.keyboard(key);
      expect(screen.getByRole("tab", { name })).toHaveFocus();
      expect(screen.getByRole("tab", { name })).toHaveAttribute("aria-selected", "true");
      expect(screen.getByRole("tabpanel", { name })).toBeInTheDocument();
    }
    await expectAccessible();
  });
});

describe("ConfirmDialog", () => {
  it("focuses Cancel first, closes on Escape and returns focus to the opener", async () => {
    const user = userEvent.setup();
    const onConfirm = vi.fn();
    function Example() {
      const [open, setOpen] = useState(false);
      return (
        <>
          <Button onClick={() => setOpen(true)}>Remove</Button>
          {open && (
            <ConfirmDialog
              title="Remove it?"
              description="Gone for good."
              confirmLabel="Yes, remove"
              onConfirm={onConfirm}
              onCancel={() => setOpen(false)}
            />
          )}
        </>
      );
    }
    render(<Example />);
    await user.click(screen.getByRole("button", { name: "Remove" }));

    const dialog = screen.getByRole("alertdialog", { name: "Remove it?" });
    expect(dialog).toHaveAccessibleDescription("Gone for good.");
    expect(screen.getByRole("button", { name: "Cancel" })).toHaveFocus();
    await expectAccessible();

    // Browsers turn Escape into a "cancel" event on the dialog.
    fireEvent(dialog, new Event("cancel", { cancelable: true }));
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remove" })).toHaveFocus();
    expect(onConfirm).not.toHaveBeenCalled();
  });
});

describe("ResponsivePanel", () => {
  const panel = (inline: boolean, open: boolean, onClose = () => {}) => (
    <ResponsivePanel label="Library" side="left" inline={inline} open={open} onClose={onClose} inlineClassName="flex">
      <input type="file" aria-label="File" />
    </ResponsivePanel>
  );

  it("is a landmark when inline, whatever `open` says", () => {
    render(panel(true, false));
    expect(screen.getByRole("complementary", { name: "Library" })).toBeInTheDocument();
  });

  it("is hidden until opened as a drawer, and closes on a backdrop click", async () => {
    const onClose = vi.fn();
    const { rerender } = render(panel(false, false, onClose));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    rerender(panel(false, true, onClose));
    await userEvent.click(screen.getByRole("dialog", { name: "Library" }));
    expect(onClose).toHaveBeenCalledOnce();
  });

  it("stays open when a file picker inside it is dismissed", () => {
    const onClose = vi.fn();
    render(panel(false, true, onClose));
    fireEvent(screen.getByLabelText("File"), new Event("cancel", { bubbles: true }));
    expect(onClose).not.toHaveBeenCalled();
  });
});
