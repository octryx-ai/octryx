import { presentation } from "../../../providers/presentation";
// German names for the block kinds, changes and sources the server lists in English, by their stable keys. A key not
// named here (a plugin's own block or event) keeps the server's title.
import type { Locale } from "../../../i18n/index";
import type { BlockKind } from "./flowEditorModel";
import type { WhenType } from "./whenModel";
import type { FlowSource } from "./workFlowsModel";

const BLOCKS_DE: Record<string, string> = {
  gather: "Aus einer Quelle lesen", compose: "Briefing schreiben", approval: "Vor dem Weitermachen fragen",
  who_does_what: "Wer macht was", team_trends: "Team-Trends", post: "Briefing posten",
};
const FIELDS_DE: Record<string, string> = {
  source: "Quelle", title: "Name", query: "Was gelesen wird", instruction: "Was geschrieben werden soll",
  question: "Frage", target: "Posten in",
};
const CHANGES_DE: Record<string, string> = {
  "work_item.created": "Ein neues Work Item",
  "work_item.status_changed": "Der Status eines Work Items ändert sich",
  "work_item.assigned": "Ein Work Item wird zugewiesen",
  "work_item.updated": "Ein Work Item ändert sich",
  "octryx.run.failed": "Ein Lauf schlägt fehl",
  "octryx.run.paused": "Ein Lauf pausiert und wartet auf jemanden",
  "octryx.pull_request.opened": "Ein Pull Request wird geöffnet",
  "octryx.check.red": "Eine Prüfung wird rot (Build, Pipeline oder Gate)",
  "octryx.pool.stalled": "Eine Sitzung im Pool wartet eine Stunde, ohne dass sie jemand übernimmt",
  "octryx.epic.done": "Alle Storys eines Epics sind erledigt",
  "source.item_new": "Ein neuer Eintrag in einer Quelle",
  "source.item_changed": "Ein Eintrag in einer Quelle ändert sich",
  "alert.received": "Ein Alarm trifft an einem Webhook ein",
  ...presentation("flowLabels"),
  "git.pull_request.opened": "Ein Pull Request wird geöffnet",
  "git.pull_request.updated": "Ein Pull Request erhält neue Commits",
  "git.pull_request.merged": "Ein Pull Request wird gemergt",
  "git.pull_request.closed": "Ein Pull Request wird ohne Merge geschlossen",
  "ci.build.passed": "Ein CI-Build ist erfolgreich",
  "ci.build.failed": "Ein CI-Build schlägt fehl",
};

// The platform's own sources; every other source keeps the name its system or plugin gives it.
const SOURCES_DE: Record<string, string> = {
  trigger: "Die Änderung, die diesen Flow gestartet hat",
  octryx: "Octryx: Läufe, Vorgänge, Epics, Prüfungen, Übergaben",
};

export const localSourceTitle = (key: string, title: string, locale: Locale): string =>
  locale === "de" ? SOURCES_DE[key] ?? title : title;

/** For display only: a request keeps the server's own title. */
export const localSources = (sources: FlowSource[], locale: Locale): FlowSource[] =>
  sources.map((source) => ({ ...source, title: localSourceTitle(source.key, source.title, locale) }));

export function localKinds(kinds: BlockKind[], locale: Locale): BlockKind[] {
  if (locale !== "de") return kinds;
  return kinds.map((kind) => (BLOCKS_DE[kind.kind] ? {
    ...kind, title: BLOCKS_DE[kind.kind],
    fields: kind.fields.map((field) => ({ ...field, label: FIELDS_DE[field.name] ?? field.label })),
  } : kind));
}

export const localWhenTypes = (types: WhenType[], locale: Locale): WhenType[] =>
  locale === "de" ? types.map((item) => ({ ...item, title: CHANGES_DE[item.type] ?? item.title })) : types;
