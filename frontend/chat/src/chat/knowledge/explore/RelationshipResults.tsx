import { text, useLocale, type Locale } from "../../../i18n/index";
import type { ChangesResult, GraphStatus } from "../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { DataTable } from "../../../layout/DataTable";
import { EmptyLine } from "../../../layout/EmptyLine";
import { MAX_RELATIONSHIPS, nextRelationshipLimit, presentFact, relationshipCountText } from "../relationshipPresenter";
import {
  activeFilterText, connectsEntity, factRowKey, filterFacts, MATCH_ORDER, relationshipMatch, type ExploreFact, type ExploreFilter,
} from "./exploreModel";
import { relationshipColumns, type RelationshipRow } from "./relationshipColumns";
import type { RelationshipAnswer, ShownRelationships } from "./useRelationshipFacts";

// The answer to the current choices: its count, what may be missing, the rows and the ways to see more of them.
export function RelationshipResults({ answer, status, filter, entity, showUnsourced, onShowUnsourced, onSelectEntity, onResetFilter }: {
  answer: RelationshipAnswer;
  status: GraphStatus | null;
  filter: ExploreFilter;
  entity: string;
  showUnsourced: boolean;
  onShowUnsourced: () => void;
  onSelectEntity: (name: string) => void;
  onResetFilter?: () => void;
}) {
  const locale = useLocale();
  const { current, shown, facts, busy, load } = answer;
  if (!current || !shown) return null;
  if (current.state !== "ok") return <EmptyLine text={stateText(current.state, locale)} />;
  const { rows, hidden } = visibleRelationships(facts, filter, showUnsourced);
  const more = nextRelationshipLimit(shown.limit, current.facts.length);
  return <>
    {rows.length ? <RelationshipCount current={current} shown={shown} status={status} visible={rows.length} loaded={facts.length} /> : null}
    <IncompleteNote pending={status?.pending_revisions ?? 0} atLimit={facts.length >= MAX_RELATIONSHIPS} />
    <RelationshipTable rows={rows} hidden={hidden} loaded={facts.length} more={Boolean(more)} filter={filter} entity={entity}
      onSelectEntity={onSelectEntity} onResetFilter={onResetFilter} />
    {hidden ? <button type="button" className="admin-panel__action-btn" onClick={onShowUnsourced}>
      {text(locale, `Show ${hidden} without a source`, `${hidden} ohne Quelle anzeigen`)}</button> : null}
    {more ? <button type="button" className="admin-panel__action-btn" disabled={busy}
      onClick={() => void load({ ...shown, limit: more })}>{text(locale, "Show more", "Mehr anzeigen")}</button> : null}
  </>;
}

// The loaded relationships that pass the browser filters, best match first, and how many lack a source.
function visibleRelationships(facts: ExploreFact[], filter: ExploreFilter, showUnsourced: boolean) {
  const narrow = { ...filter, text: "" };
  const order = (fact: ExploreFact) => MATCH_ORDER.indexOf(relationshipMatch(fact, filter.text) ?? "name");
  const visible = filterFacts(facts, narrow, showUnsourced).sort((a, b) => order(a) - order(b));
  const rows: RelationshipRow[] = visible.map((fact, index) => ({ fact, key: factRowKey(fact, index) }));
  return { rows, hidden: filterFacts(facts, narrow, true).length - visible.length };
}

function RelationshipCount({ current, shown, status, visible, loaded }: {
  current: ChangesResult; shown: ShownRelationships; status: GraphStatus | null; visible: number; loaded: number;
}) {
  const locale = useLocale();
  return <p className="knowledge-explore__count" role="status"
    title={statusLine(status, current.facts_workspace, locale)}>
    {relationshipCountText(current, Boolean(shown.query), shown.version, locale)}
    {visible < loaded ? locale === "de" ? ` Davon sind ${visible} von ${loaded} sichtbar.` : ` ${visible} of these ${loaded} are listed below.` : ""}</p>;
}

function RelationshipTable({ rows, hidden, loaded, more, filter, entity, onSelectEntity, onResetFilter }: {
  rows: RelationshipRow[];
  hidden: number;
  loaded: number;
  more: boolean;
  filter: ExploreFilter;
  entity: string;
  onSelectEntity: (name: string) => void;
  onResetFilter?: () => void;
}) {
  const locale = useLocale();
  const filters = activeFilterText(filter, locale);
  const selectedKey = entity ? rows.find((row) => connectsEntity(row.fact, entity))?.key ?? null : null;
  return <DataTable<RelationshipRow> label={text(locale, "Relationships", "Beziehungen")} columns={relationshipColumns(onSelectEntity, filter.text, locale)}
    rows={rows} rowKey={(row) => row.key} selectedKey={selectedKey}
    onOpen={(row) => onSelectEntity(presentFact(row.fact).subject)}
    empty={{
      text: emptyText(filters, loaded, more, hidden, locale),
      action: filters && onResetFilter ? { label: text(locale, "Reset filters", "Filter zurücksetzen"), onClick: onResetFilter } : undefined,
    }} testId="explore-relationships" />;
}

function emptyText(filters: string, loaded: number, more: boolean, hidden: number, locale: Locale): string {
  if (locale === "de") {
    const scope = more ? ` unter den bisher ${loaded} geladenen Beziehungen` : "";
    const omitted = hidden ? ` Ohne Quelle ausgeblendet – ${hidden}.` : "";
    return `${filters ? `Kein Treffer für ${filters}` : "Keine Beziehungen"}${scope}.${omitted}`;
  }
  const scope = more ? ` among the ${loaded} loaded so far` : "";
  const unsourced = hidden ? ` ${hidden} without a source ${hidden === 1 ? "is" : "are"} hidden.` : "";
  return filters ? `No relationship matches ${filters}${scope}.${unsourced}` : `No relationships to show${scope}.${unsourced}`;
}

function stateText(state: string, locale: Locale): string {
  if (state === "not_extracted") return text(locale, "No relationships have been extracted for this version yet.", "Für diese Version wurden noch keine Beziehungen extrahiert.");
  if (state === "no_sources") return text(locale, "There are no documents for this product up to this version.", "Für dieses Produkt gibt es bis zu dieser Version keine Dokumente.");
  return text(locale, "Relationships cannot be shown right now. Try again later.", "Beziehungen sind vorübergehend nicht verfügbar. Versuchen Sie es später erneut.");
}

function IncompleteNote({ pending, atLimit }: { pending: number; atLimit: boolean }) {
  const locale = useLocale();
  const notes = [
    pending ? locale === "de" ? `Extraktion für ${pending} Dokumente ausstehend. Beziehungen können fehlen.` : `${pending} ${pending === 1 ? "document is" : "documents are"} waiting for extraction, so relationships may be missing.` : "",
    atLimit ? locale === "de" ? `Maximal ${MAX_RELATIONSHIPS} Beziehungen. Grenzen Sie die Suche mit Begriff, Version oder „Nur Änderungen“ ein.` : `The list stops at ${MAX_RELATIONSHIPS} relationships. A term, another version or Only changes may reach others.` : "",
  ].filter(Boolean);
  return notes.length ? <p className="knowledge-explore__count" role="status">{notes.join(" ")}</p> : null;
}

// The extraction counts and the evidence Workspace, kept for the tooltip of the count line.
function statusLine(status: GraphStatus | null, factsWorkspace: string | undefined, locale: Locale): string | undefined {
  const parts = [
    status ? locale === "de" ? `${status.episodes} extrahierte Abschnitte` : `${status.episodes} extracted sections` : "",
    factsWorkspace ? locale === "de" ? `Beleg-Workspace · ${factsWorkspace}` : `Evidence workspace: ${factsWorkspace}` : "",
  ].filter(Boolean);
  return parts.length ? parts.join(" · ") : undefined;
}
