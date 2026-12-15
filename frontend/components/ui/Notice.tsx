import type { ReactNode } from "react";
import { cx } from "./cx";

const TONES = {
  error: "bg-rose-50 text-rose-800",
  warning: "bg-amber-50 text-amber-900",
};

/** An inline message. Errors are announced to screen readers as soon as they appear. */
export function Notice({ tone, className, children }: { tone: keyof typeof TONES; className?: string; children: ReactNode }) {
  return (
    <p
      role={tone === "error" ? "alert" : undefined}
      className={cx("rounded-lg px-3 py-2 text-sm wrap-anywhere", TONES[tone], className)}
    >
      {children}
    </p>
  );
}
