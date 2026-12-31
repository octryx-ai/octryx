import type { ReactNode } from "react";

export type AdminExternalNavEntry = { group: string; key: string; label: string; icon: ReactNode; onSelect: () => void; current?: boolean; position?: "start" | "end" };

export function AdminExternalNavButtons({ entries }: { entries: AdminExternalNavEntry[] }) {
  return (
    <>
      {entries.map((entry) => (
        <div key={entry.key} className="admin-panel__tab-tree">
          <button type="button" className={entry.current ? "admin-panel__tab admin-panel__tab--active" : "admin-panel__tab"} aria-current={entry.current ? "page" : undefined} onClick={entry.onSelect} aria-label={entry.label}
            title={entry.label} data-entry={entry.key}>
            {entry.icon}
            <span className="admin-panel__tab-label">{entry.label}</span>
          </button>
        </div>
      ))}
    </>
  );
}
