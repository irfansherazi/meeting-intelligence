/** The round number that ties a citation in the text to its entry in the source list. */
export function NumberBadge({ children }: { children: number }) {
  return (
    <span className="inline-grid size-5 shrink-0 place-items-center rounded-full bg-accent-soft text-xs font-medium text-accent">
      {children}
    </span>
  );
}
