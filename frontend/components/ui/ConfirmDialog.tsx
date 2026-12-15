"use client";

import { useId } from "react";
import { Button } from "./Button";
import { ModalDialog } from "./ModalDialog";

interface Props {
  title: string;
  description: string;
  confirmLabel: string;
  onConfirm: () => void;
  onCancel: () => void;
}

/** Confirmation for a destructive action. Cancel comes first, so it has the initial focus. */
export function ConfirmDialog({ title, description, confirmLabel, onConfirm, onCancel }: Props) {
  const id = useId();
  return (
    <ModalDialog
      role="alertdialog"
      aria-labelledby={`${id}-title`}
      aria-describedby={`${id}-description`}
      onClose={onCancel}
      className="m-auto w-[min(26rem,calc(100vw-2rem))] rounded-2xl bg-white shadow-xl"
    >
      <div className="p-5">
        <h2 id={`${id}-title`} className="text-base font-semibold">
          {title}
        </h2>
        <p id={`${id}-description`} className="mt-2 text-sm text-muted wrap-anywhere">
          {description}
        </p>
        <div className="mt-5 flex justify-end gap-2">
          <Button onClick={onCancel}>Cancel</Button>
          <Button variant="danger" onClick={onConfirm}>
            {confirmLabel}
          </Button>
        </div>
      </div>
    </ModalDialog>
  );
}
