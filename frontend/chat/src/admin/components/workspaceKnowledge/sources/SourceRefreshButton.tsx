import type { SourceConnector } from "../../../../features/workspaceKnowledge/connectorTypes";
import { sourceName } from "../../../../features/workspaceKnowledge/sources/sourceState";
import { text, useLocale } from "../../../../i18n/index";
import type { Locale } from "../../../../i18n/index";
import { syncAvailability } from "./sourceRowModel";
import type { SourceActivity, SyncAvailability } from "./sourceRowModel";

function refreshLabel(locale: Locale, name: string, availability: SyncAvailability): string {
  if (availability === "syncing") return text(locale, `Syncing ${name}…`, `${name} wird synchronisiert…`);
  if (availability === "paused") return text(locale, `Sync ${name}: resume the source first`, `${name} synchronisieren: Quelle zuerst fortsetzen`);
  if (availability === "busy") return text(locale, `Sync ${name}: wait for the current action`, `${name} synchronisieren: laufende Aktion abwarten`);
  return text(locale, `Sync ${name} now`, `${name} jetzt synchronisieren`);
}

// The row's refresh icon, named after its source. It stays focusable while it cannot sync (aria-disabled, not
// disabled), so the keyboard keeps its place during a sync and the name says why it waits.
export function SourceRefreshButton({ connector, busy, running, gone, onRun }: SourceActivity & {
  connector: SourceConnector; onRun: (connector: SourceConnector) => void;
}) {
  const locale = useLocale();
  const availability = syncAvailability(connector, { busy, running, gone });
  if (availability === "unsupported") return null;
  const label = refreshLabel(locale, sourceName(connector), availability);
  const ready = availability === "ready";
  return (
    <button type="button" className="knowledge-source__refresh" aria-label={label} title={label} aria-disabled={!ready}
      aria-busy={availability === "syncing"} data-testid="source-refresh" onClick={() => { if (ready) onRun(connector); }}>
      <svg viewBox="0 0 20 20" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
        <path d="M15.5 3.5v3.75h-3.75" />
        <path d="M4.8 6.2A6.5 6.5 0 0 1 15.5 7.25" />
        <path d="M4.5 16.5v-3.75h3.75" />
        <path d="M15.2 13.8A6.5 6.5 0 0 1 4.5 12.75" />
      </svg>
    </button>
  );
}
