import { useId, type ReactNode } from "react";
import { formatLocaleDate, formatLocaleNumber, localTimeZone, useLocale } from "../../i18n/index";
import { WorkspaceGlyph } from "./WorkspaceGlyph";

export type HomeRow = { id: string; href: string; title: string; state: string; at?: string | null };

export function RefreshButton({ label, busy, onRefresh }: { label: string; busy: boolean; onRefresh: () => void }) {
  // aria-disabled instead of disabled: a refresh must not drop keyboard focus.
  return (
    <button type="button" className="workspace-home__icon-button" aria-label={label} title={label} aria-disabled={busy}
      onClick={() => { if (!busy) onRefresh(); }}>
      <WorkspaceGlyph className="workspace-home__glyph" path="M13 8a5 5 0 1 1-1.5-3.6L13 6M13 2.5V6H9.5" />
    </button>
  );
}

export function WorkspaceHomeSection({ title, rows, count, status = "", error = "", busy = false, action }: {
  title: string;
  rows: readonly HomeRow[];
  count?: number | null;
  status?: string;
  error?: string;
  busy?: boolean;
  action?: ReactNode;
}) {
  const locale = useLocale();
  const titleId = useId();
  return (
    <section className="workspace-home__section" aria-labelledby={titleId} aria-busy={busy}>
      <div className="workspace-home__section-head">
        <h3 id={titleId}>{title}</h3>
        {typeof count === "number" ? <span className="workspace-home__count">{formatLocaleNumber(locale, count)}</span> : null}
        {action}
      </div>
      {error ? <p className="workspace-home__error" role="alert">{error}</p> : null}
      <div className="workspace-home__status" role="status">{status}</div>
      {rows.length ? (
        <ul className="workspace-home__rows">
          {rows.map((row) => {
            const date = formatLocaleDate(locale, row.at, localTimeZone(), "");
            return (
              <li key={row.id}>
                <a href={row.href}>{row.title}</a>
                {row.state ? <span className="workspace-home__state">{row.state}</span> : null}
                {date ? <time dateTime={row.at ?? undefined}>{date}</time> : null}
              </li>
            );
          })}
        </ul>
      ) : null}
    </section>
  );
}
