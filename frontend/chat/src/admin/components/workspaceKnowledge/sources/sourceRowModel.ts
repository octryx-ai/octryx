import { providerKnowledge } from "../../../../features/providers/installedKnowledge";
import { KIND_LABEL } from "../../../../features/workspaceKnowledge/connectorDisplay";
import type { SourceConnector } from "../../../../features/workspaceKnowledge/connectorTypes";
import { isLocalSnapshot } from "../../../../features/workspaceKnowledge/gitRepositoryScope";
import type { ActionMenuItem } from "../../../../features/workflowSurfaces/ActionMenu";
import { text } from "../../../../i18n/index";
import type { Locale } from "../../../../i18n/index";

const CONFIGURABLE_KINDS = new Set(Object.keys(KIND_LABEL));

export type SourceActions = {
  onRun: (connector: SourceConnector) => void;
  onShow: (connector: SourceConnector) => void;
  onEdit: (connector: SourceConnector) => void;
  onToggle: (connector: SourceConnector) => void;
  onReleases: (connector: SourceConnector) => void;
  onDelete: (connector: SourceConnector) => void;
  onOpenUploads: () => void;
};

export type SyncAvailability = "ready" | "syncing" | "paused" | "busy" | "unsupported";

/** What the page is doing with a source; `gone`: its connector is known not to be installed. */
export type SourceActivity = { busy: boolean; running: boolean; gone?: boolean };

/** Whether a sync can start now, and if not, why: the one rule of the refresh icon, the row menu and the detail. */
export function syncAvailability(connector: SourceConnector, { busy, running, gone = false }: SourceActivity): SyncAvailability {
  // A local snapshot is created and fed by the launcher: read-only here, no edit and no sync. A source whose connector
  // is gone stays as a record that can only be removed.
  if (gone || isLocalSnapshot(connector)) return "unsupported";
  if (connector.running || running) return "syncing";
  if (connector.state === "paused") return "paused";
  return busy ? "busy" : "ready";
}

export function sourceMenuItems(connector: SourceConnector,
  { busy, running, gone, locale = "en" }: SourceActivity & { locale?: Locale }, actions: SourceActions): ActionMenuItem[] {
  const paused = connector.state === "paused";
  const sync = syncAvailability(connector, { busy, running, gone });
  const configurable = sync !== "unsupported" && CONFIGURABLE_KINDS.has(connector.kind);
  const syncing = connector.running || running;
  return [
    ...(sync === "unsupported" ? [] : [{
      label: syncing ? text(locale, "Syncing…", "Wird synchronisiert…") : text(locale, "Sync now", "Jetzt synchronisieren"),
      onSelect: () => actions.onRun(connector), disabled: sync !== "ready",
    }]),
    ...(configurable ? [
      { label: paused ? text(locale, "Resume", "Fortsetzen") : text(locale, "Pause", "Pausieren"), onSelect: () => actions.onToggle(connector), disabled: busy },
      { label: text(locale, "Edit", "Bearbeiten"), onSelect: () => actions.onEdit(connector), disabled: busy },
      ...(providerKnowledge.some((item) => item.kind === connector.kind && item.releaseSync) ? [{ label: "Releases", onSelect: () => actions.onReleases(connector), disabled: busy }] : []),
    ] : []),
    { label: syncing ? text(locale, "Remove (wait until the sync finishes)", "Entfernen (nach Ende der Synchronisierung)") : text(locale, "Remove", "Entfernen"),
      onSelect: () => actions.onDelete(connector), danger: true, disabled: busy || syncing },
  ];
}

export type SourceFilter = { kind: string; state: string };
export const NO_SOURCE_FILTER: SourceFilter = { kind: "", state: "" };

// Problems first, otherwise the server's order; the open or just saved source stays visible under any filter.
export function filterSources(connectors: SourceConnector[], filter: SourceFilter,
  wordOf: (connector: SourceConnector) => string, selectedKey: string | null = null): SourceConnector[] {
  const shown = connectors.filter((connector) => connector.connector_key === selectedKey
    || ((!filter.kind || connector.kind === filter.kind) && (!filter.state || wordOf(connector) === filter.state)));
  const needsSomeone = (connector: SourceConnector) => wordOf(connector) === "Needs attention";
  return [...shown.filter(needsSomeone), ...shown.filter((connector) => !needsSomeone(connector))];
}

export function sourcePageHref(workspaceId: string, connectorKey: string): string {
  const params = new URLSearchParams({ area: "knowledge", tab: "workspaceKnowledge", workspace_id: workspaceId, source: connectorKey, source_view: "page" });
  return `/chat?${params.toString()}`;
}

