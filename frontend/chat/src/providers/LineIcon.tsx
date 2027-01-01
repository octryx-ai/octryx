import type { ReactNode } from "react";

/** A drawn mark for a provider without a brand glyph. */
export function LineIcon({ width = "1.8", children }: { width?: string; children: ReactNode }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={width} strokeLinecap="round" strokeLinejoin="round">
      {children}
    </svg>
  );
}
