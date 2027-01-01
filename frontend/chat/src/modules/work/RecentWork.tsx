import { useEffect, useState } from "react";
import {
  isClosedItem, loadWorkItemsPage, RefreshButton, WorkspaceHomeSection, type WorkItem,
} from "../../chat/moduleApi";
import { workspaceHref } from "../../features/extensions/workspaceHomeContext";
import type { ViewContext } from "../../foundry/contracts";
import { text, useLocale } from "../../i18n/index";
import { workStateWords } from "./workStateWords";

const byOpenThenNewest = (a: WorkItem, b: WorkItem) =>
  Number(isClosedItem(a)) - Number(isClosedItem(b)) || (b.updated_at || "").localeCompare(a.updated_at || "");

export function RecentWork({ context }: { context: ViewContext }) {
  const id = context.workspaceId;
  const locale = useLocale();
  const [attempt, refresh] = useState(0);
  const [page, setPage] = useState<{ workspaceId: string; items: WorkItem[]; total: number | null }>();
  const [phase, setPhase] = useState<"loading" | "ready" | "failed">("loading");
  useEffect(() => {
    if (!id) return;
    let active = true;
    setPhase("loading");
    loadWorkItemsPage(0, 12, id).then(({ items, total }) => {
      if (!active) return;
      const own = items.filter((item) => item.project_id === id);
      // A page with foreign items was not counted for this workspace.
      setPage({ workspaceId: id, items: own, total: own.length === items.length ? total : null });
      setPhase("ready");
    }).catch(() => { if (active) setPhase("failed"); });
    return () => { active = false; };
  }, [id, attempt]);
  if (!id) return null;
  const shown = page?.workspaceId === id ? page : undefined;
  const rows = [...(shown?.items ?? [])].sort(byOpenThenNewest).slice(0, 5);
  const loading = phase === "loading";
  const status = loading
    ? shown ? text(locale, "Refreshing…", "Wird aktualisiert…") : text(locale, "Loading…", "Wird geladen…")
    : phase === "ready" && !rows.length
      ? text(locale, "No recent work items in this workspace.", "Keine aktuellen Arbeitsaufgaben in diesem Arbeitsbereich.") : "";
  return <WorkspaceHomeSection title={text(locale, "Recent work", "Aktuelle Arbeit")} count={shown?.total} busy={loading}
    status={status}
    error={phase === "failed" ? text(locale, "Work items unavailable.", "Arbeitsaufgaben nicht verfügbar.") : ""}
    action={<RefreshButton label={text(locale, "Refresh work items", "Arbeitsaufgaben aktualisieren")} busy={loading}
      onRefresh={() => refresh((count) => count + 1)} />}
    rows={rows.map((row) => ({
      id: row.id, title: row.title || row.source_key, state: workStateWords(row.work_state, locale), at: row.updated_at,
      href: workspaceHref(id, { area: "work", work_view: "table", work_item_id: row.id }),
    }))} />;
}
