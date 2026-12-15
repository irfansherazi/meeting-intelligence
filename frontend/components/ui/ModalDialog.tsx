"use client";

import { useLayoutEffect, useRef, type ComponentProps } from "react";
import { cx } from "./cx";

/**
 * A native modal <dialog>, open for as long as it is mounted. The browser traps
 * focus and makes the page behind it inert; this adds Escape and backdrop
 * clicks, and hands focus back to whatever opened it.
 */
export function ModalDialog({ onClose, className, ...rest }: Omit<ComponentProps<"dialog">, "onClose"> & { onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);

  useLayoutEffect(() => {
    const dialog = ref.current;
    const opener = document.activeElement;
    dialog?.showModal();
    return () => {
      dialog?.close();
      if (opener instanceof HTMLElement) opener.focus({ preventScroll: true });
    };
  }, []);

  return (
    <dialog
      ref={ref}
      onCancel={(event) => {
        // File inputs inside the dialog also fire a bubbling "cancel" when their picker is dismissed.
        if (event.target !== event.currentTarget) return;
        event.preventDefault();
        onClose();
      }}
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
      className={cx("text-ink backdrop:bg-black/40", className)}
      {...rest}
    />
  );
}
