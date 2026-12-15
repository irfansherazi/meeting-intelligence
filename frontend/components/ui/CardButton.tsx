import type { ComponentProps } from "react";
import { cx } from "./cx";

/** A bordered card that is one big button: suggestions, passages, insights. */
export function CardButton({ className, ...rest }: ComponentProps<"button">) {
  return (
    <button
      type="button"
      className={cx(
        "w-full rounded-xl border border-line bg-white p-3 text-left text-sm transition",
        "hover:border-accent hover:bg-accent-soft/40 disabled:opacity-50",
        className,
      )}
      {...rest}
    />
  );
}
