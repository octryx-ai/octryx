// Shared presentational parts of the identity edit panels: check and chevron icons, section label and section outcome.
import type { ReactNode } from "react";

export type SectionNoteValue = { tone: "ok" | "error"; text: string } | null;

export function CheckIcon() {
  return (
    <svg
      viewBox="0 0 20 20"
      aria-hidden="true"
      width="11"
      height="11"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M4.5 10.5 8.5 14.5 15.5 6" />
    </svg>
  );
}

export function ChevronIcon() {
  return (
    <svg
      viewBox="0 0 20 20"
      aria-hidden="true"
      width="11"
      height="11"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
    >
      <path d="M5 7.5 10 12.5 15 7.5" />
    </svg>
  );
}

export function SectionLabel({ children }: { children: ReactNode }) {
  return <p className="user-edit-panel__section-label">{children}</p>;
}

/** The outcome of the last request of a section or panel, announced where the change was made. */
export function SectionNote({ note }: { note?: SectionNoteValue }) {
  if (!note) return null;
  return (
    <p className={`user-edit-panel__note user-edit-panel__note--${note.tone}`} role={note.tone === "error" ? "alert" : "status"}>
      {note.text}
    </p>
  );
}
