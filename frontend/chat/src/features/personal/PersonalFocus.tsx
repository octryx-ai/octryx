import { useEffect, useId, useRef, useState } from "react";
import { formatLocaleDate, formatLocaleDateTime, localTimeZone, text, useLocale } from "../../i18n/index";
import {
  coverageLabel, expandLabel, hintLabel, hintTitle, priorityLabel, priorityViews, scopedLink,
  type Hint, type Page, type Priority, type PriorityView, type Request,
} from "./focusModel";
import "./personalFocus.css";

type Props = {
  workspace: string;
  request: Request;
  native?: {
    decisions: string[]; tasks: string[]; open: (row: Priority) => void; revision: number;
    browse: (view: PriorityView) => void;
    reportVisible?: (ids: string) => void;
  };
};

function usePage<T>(request: Request, path: string, attempt: string) {
  const [result, set] = useState<{ path: string; attempt: string; page?: Page<T>; checkedAt?: string; failed?: boolean }>();
  useEffect(() => {
    let active = true;
    set(undefined);
    request<Page<T>>(path).then((page) => {
      if (!Array.isArray(page.items)) throw new Error("Invalid queue");
      if (active) set({ path, attempt, page, checkedAt: new Date().toISOString() });
    }).catch(() => { if (active) set({ path, attempt, failed: true }); });
    return () => { active = false; };
  }, [request, path, attempt]);
  return result?.path === path && result.attempt === attempt ? result : undefined;
}

function Evidence({ hint, workspace, request, native, checkedAt, onHide }: { hint: Hint; checkedAt?: string; onHide: () => void } & Props) {
  const locale = useLocale();
  const [state, set] = useState<"open" | "saving" | "error">("open");
  const href = scopedLink(hint.link?.href, workspace);
  if (!href) return null;
  async function hide() {
    set("saving");
    try {
      await request("/api/v1/attention/dismiss", { method: "POST", body: JSON.stringify({ key: hint.key }) });
      onHide();
    } catch { set("error"); }
  }
  const content = <><strong>{hintTitle(locale, hint.title)}</strong><span>{hintLabel(locale, hint)}</span></>;
  return <li className="pf-evidence">
    {native ? <div className="pf-description">{content}</div> : <a href={href}>{content}</a>}
    {hint.created_at && <time dateTime={hint.created_at}>{formatLocaleDateTime(locale, hint.created_at, localTimeZone())}</time>}
    {!hint.created_at && checkedAt && <time dateTime={checkedAt}>
      {text(locale, "Checked ", "Geprüft ")}{formatLocaleDateTime(locale, checkedAt, localTimeZone())}
    </time>}
    <div className="pf-tools">
      <details>
        <summary>{text(locale, "Evidence", "Belege")} ({hint.signal.evidence.length})</summary>
        {hint.signal.evidence.map((ref) => <code key={ref} dir="auto">{ref}</code>)}
      </details>
      <button type="button" className="admin-panel__action-btn" disabled={state === "saving"} onClick={() => void hide()}>
        {text(locale, "Hide for 7 days", "7 Tage ausblenden")}
      </button>
    </div>
    {state === "error" && <span role="alert">{text(locale, "Could not hide this update.", "Ausblenden fehlgeschlagen.")}</span>}
  </li>;
}

function usePriorities({ workspace, request, native }: Props) {
  const [refresh, reload] = useState(0);
  const [hidden, hide] = useState<string[]>([]);
  const [expanded, expand] = useState(false);
  const [cursors, setCursors] = useState<string[]>([]);
  const heading = useRef<HTMLHeadingElement>(null);
  const decisions = cursors.length > 0;
  function changePage(next: string[]) {
    setCursors(next);
    expand(false);
    heading.current?.focus();
  }
  const query = "?workspace_id=" + encodeURIComponent(workspace);
  const revision = JSON.stringify([refresh, native?.revision, native?.decisions, native?.tasks]);
  const cursor = decisions ? "&decision_after=" + encodeURIComponent(cursors[cursors.length - 1]) : "";
  const queue = usePage<Priority>(request, "/api/v1/attention/personal" + query + cursor, revision);
  const hints = usePage<Hint>(request, "/api/v1/attention/signals" + query, JSON.stringify([refresh, native?.revision]));
  const items = (queue?.page?.items ?? []).filter((row) =>
    scopedLink(row.href, workspace) && (decisions || (
      !(native?.decisions.includes(row.id) && row.kind === "decision") &&
      !(native?.tasks.includes(row.id) && row.kind === "task" && !row.due_at))));
  const changes = (hints?.page?.items ?? []).filter((row) =>
    row.signal && row.key.startsWith("signal:") && !hidden.includes(row.key) && scopedLink(row.link?.href, workspace));
  const failed = queue?.failed || hints?.failed;
  const truncated = Boolean(queue?.page?.truncated);
  const visible = expanded || decisions ? items : items.slice(0, 4);
  const report = native?.reportVisible;
  const shownTasks = visible.filter((row) => row.kind === "task").map((row) => row.id).join(",");
  useEffect(() => {
    report?.(shownTasks);
    return () => report?.("");
  }, [report, shownTasks]);
  return {
    heading, decisions, changePage, cursors, queue, hints, items, changes, failed, truncated, visible,
    expanded, expand, hide, reload,
  };
}

function PriorityRow({ row, workspace, native }: Pick<Props, "workspace" | "native"> & { row: Priority }) {
  const locale = useLocale();
  const at = row.due_at || row.updated_at;
  const content = <>
      <span className="pf-meta"><b>{priorityLabel(locale, row.reason)}</b>
        {at && <time dateTime={at}>{row.due_at && text(locale, "Due ", "Fällig ")}
          {at.length === 10 ? formatLocaleDate(locale, at, "UTC") : formatLocaleDateTime(locale, at, localTimeZone())}</time>}</span>
      <strong>{row.ticket && !row.title.startsWith(row.ticket) ? row.ticket + " · " : ""}{row.title}</strong>
      {row.step && <span>{row.step}</span>}
  </>;
  return <li data-state={row.kind}>
    {native ? <button className="pf-open" type="button" onClick={() => native.open(row)}>{content}</button>
      : <a href={scopedLink(row.href, workspace)!}>{content}</a>}
  </li>;
}

export function PersonalFocus({ workspace, request, native }: Props) {
  const locale = useLocale();
  const id = useId();
  const {
    heading, decisions, changePage, cursors, queue, hints, items, changes, failed, truncated, visible,
    expanded, expand, hide, reload,
  } = usePriorities({ workspace, request, native });
  return <section className="personal-focus" aria-labelledby={id}>
    <header>
      <h3 id={id} ref={heading} tabIndex={-1}>{decisions ? text(locale, "Decisions", "Entscheidungen")
        : text(locale, "My priorities", "Meine Prioritäten")}</h3>
      <button type="button" onClick={() => { hide([]); reload((n) => n + 1); }} disabled={!queue || !hints}>
        {text(locale, "Refresh", "Aktualisieren")}
      </button>
    </header>
    {decisions && <div className="pf-browse">
      <button type="button" onClick={() => changePage([])}>{text(locale, "My priorities", "Meine Prioritäten")}</button>
      {cursors.length > 1 && <button type="button" onClick={() => changePage(cursors.slice(0, -1))}>
        {text(locale, "Previous", "Zurück")}</button>}
      {queue?.page?.next && <button type="button" onClick={() => changePage([...cursors, queue.page!.next!])}>
        {text(locale, "Next", "Weiter")}</button>}
    </div>}
    {!queue && <p role="status">{text(locale, "Loading priorities…", "Prioritäten werden geladen…")}</p>}
    {queue?.page && !items.length && !queue.page.truncated && (decisions || !native) && <p role="status">
      {decisions ? text(locale, "No pending decisions here.", "Hier sind keine Entscheidungen offen.")
        : text(locale, "No open priorities.", "Keine offenen Prioritäten.")}</p>}
    {!!visible.length && <ul>{visible.map((row) => (
      <PriorityRow key={row.id} row={row} workspace={workspace} native={native} />
    ))}</ul>}
    {!decisions && items.length > 4 && <button type="button" aria-expanded={expanded} onClick={() => expand(!expanded)}>
      {expanded ? text(locale, "Show less", "Weniger anzeigen") : expandLabel(locale, truncated, items.length)}
    </button>}
    {!decisions && truncated && <div className="pf-browse">
      <span role="status">{text(locale, "More priorities are available.", "Weitere Prioritäten vorhanden.")}</span>
      <button type="button" onClick={() => changePage(["0"])}>{text(locale, "Decisions", "Entscheidungen")}</button>
      {priorityViews(locale, workspace).map(({ view, href, label }) => native
        ? <button type="button" key={view} onClick={() => native.browse(view)}>{label}</button>
        : <a key={view} href={href}>{label}</a>)}
    </div>}
    {!decisions && !hints && <p role="status">{text(locale, "Checking for updates…", "Änderungen werden geprüft…")}</p>}
    {!decisions && !!changes.length && <section className="pf-updates">
      <h4>{text(locale, "Changes to review", "Änderungen prüfen")}</h4>
      <ul>{changes.map((hint) => <Evidence native={native} key={hint.key} hint={hint} workspace={workspace} request={request}
        checkedAt={hints?.checkedAt} onHide={() => hide((keys) => [...keys, hint.key])} />)}</ul>
    </section>}
    {failed && <p role="alert">{text(locale, "Some information could not be loaded. Refresh to retry.",
      "Einige Daten fehlen. Bitte erneut aktualisieren.")}</p>}
    {!decisions && hints?.page?.partial && <p role="status">{coverageLabel(locale, hints.page)}</p>}
  </section>;
}
