"use client";

import type { ReactNode } from "react";
import { cx } from "./cx";
import { ModalDialog } from "./ModalDialog";

interface Props {
  label: string;
  side: "left" | "right";
  /** True when there is room to show the panel beside the content. */
  inline: boolean;
  /** Only matters when the panel is not inline. */
  open: boolean;
  onClose: () => void;
  /** Width and visibility of the inline version. */
  inlineClassName: string;
  children: ReactNode;
}

/** A side panel that sits in the layout on wide screens and becomes a modal drawer on narrow ones. */
export function ResponsivePanel({ label, side, inline, open, onClose, inlineClassName, children }: Props) {
  if (inline) {
    return (
      <aside
        aria-label={label}
        className={cx("shrink-0 flex-col border-line bg-white", side === "left" ? "border-r" : "border-l", inlineClassName)}
      >
        {children}
      </aside>
    );
  }
  if (!open) return null;
  return (
    <ModalDialog
      aria-label={label}
      onClose={onClose}
      className={cx(
        "m-0 flex h-dvh max-h-none max-w-none flex-col bg-white shadow-xl",
        side === "left" ? "w-[min(20rem,88vw)]" : "ml-auto w-full sm:w-[min(28rem,90vw)]",
      )}
    >
      {children}
    </ModalDialog>
  );
}
