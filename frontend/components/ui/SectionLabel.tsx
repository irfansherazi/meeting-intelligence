import type { ComponentProps } from "react";
import { cx } from "./cx";

/** Small uppercase label. `as` picks the element, so the heading outline stays correct wherever it is used. */
export function SectionLabel({ as: Tag = "p", className, ...rest }: ComponentProps<"h2"> & { as?: "p" | "h2" | "h3" }) {
  return <Tag className={cx("text-xs font-medium uppercase tracking-wider text-muted", className)} {...rest} />;
}
