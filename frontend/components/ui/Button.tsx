import type { ComponentProps } from "react";
import { cx } from "./cx";

const VARIANTS = {
  primary: "bg-accent font-medium text-white hover:opacity-90",
  secondary: "border border-line bg-white hover:bg-black/5",
  danger: "bg-rose-700 font-medium text-white hover:opacity-90",
  ghost: "text-muted hover:bg-black/5 hover:text-ink",
};

// Every size is at least 24px tall (WCAG 2.2, 2.5.8) and grows on touch screens.
const SIZES = {
  sm: "min-h-7 px-2.5 py-1 text-xs pointer-coarse:min-h-10",
  md: "min-h-9 px-3.5 py-1.5 text-sm pointer-coarse:min-h-11",
  icon: "grid size-8 shrink-0 place-items-center text-lg leading-none pointer-coarse:size-11",
};

type Common = Omit<ComponentProps<"button">, "aria-label"> & { variant?: keyof typeof VARIANTS };
/** An icon-only button has no visible text, so the type makes its label mandatory. */
type Props = Common & ({ size?: "sm" | "md"; "aria-label"?: string } | { size: "icon"; "aria-label": string });

export function Button({ variant = "secondary", size = "md", className, type = "button", ...rest }: Props) {
  return (
    <button
      type={type}
      className={cx("rounded-lg transition disabled:opacity-50", VARIANTS[variant], SIZES[size], className)}
      {...rest}
    />
  );
}
