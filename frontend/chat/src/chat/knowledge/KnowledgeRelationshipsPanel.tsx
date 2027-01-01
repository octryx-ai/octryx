import { text, useLocale } from "../../i18n/index";
import { useEffect, useState } from "react";
import type { GraphStatus } from "../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import type { AdminTab } from "../../features/governance/adminPanelTypes.governance";
import { EmptyLine } from "../../layout/EmptyLine";
import { LoadingState } from "../../layout/LoadingState";
import type { ExploreFact, ExploreFilter } from "./explore/exploreModel";
import { RelationshipResults } from "./explore/RelationshipResults";
import { missingVersionText, startScope } from "./explore/relationshipScope";
import { useRelationshipFacts } from "./explore/useRelationshipFacts";
import { useRelationshipScope, type RelationshipScope } from "./explore/useRelationshipScope";
import { firstVersionedProduct, latestVersion, versionsOf } from "../../features/workspaceKnowledge/productVersions";
import "./knowledge-contribution.css";

type Props = {
  workspaceId: string;
  canManageSources?: boolean;
  canManageChanges?: boolean;
  filter: ExploreFilter;
  entity: string;
  onSelectEntity: (name: string) => void;
  // The loaded relationships, so the page offers the kinds and origins they carry and the entity panel lists them.
  onFacts: (facts: ExploreFact[]) => void;
  onBusy: (busy: boolean) => void;
  onOpen: (tab: AdminTab) => void;
  onResetFilter?: () => void;
  // Whether there is nothing to filter at all, so the page offers no filter form above the notice.
  onNothingExtracted?: (nothing: boolean) => void;
};

// Explore → List (page id knowledgeRelationships): one row per relationship. The term asks the server, whose results all
// stay listed with the reason they matched; kind and origin narrow in the browser.
export function KnowledgeRelationshipsPanel({
  workspaceId, canManageSources, canManageChanges, filter, entity, onSelectEntity, onFacts, onBusy, onOpen, onResetFilter,
  onNothingExtracted,
}: Props) {
  const locale = useLocale();
  const scope = useRelationshipScope(workspaceId);
  const { linked, products, product, version, scopeNote, status } = scope;
  const [showUnsourced, setShowUnsourced] = useState(false);
  const nothingExtracted = status !== null && status.episodes === 0;
  useEffect(() => { onNothingExtracted?.(nothingExtracted); }, [nothingExtracted, onNothingExtracted]);
  const answer = useRelationshipFacts({ workspaceId, scope, query: filter.text, paused: nothingExtracted, onFacts, onBusy });
  const error = scope.error ?? answer.error;
  if (nothingExtracted) {
    return <RelationshipsEmptyState status={status} canManageSources={canManageSources} canManageChanges={canManageChanges} hasVersions={Boolean(firstVersionedProduct(products))} onOpen={onOpen} />;
  }
  return <section className="knowledge-contribution knowledge-relationships" aria-label={text(locale, "Relationships", "Beziehungen")}>
    <RelationshipOptions scope={scope} />
    {scopeNote ? <p className="knowledge-explore__count" role="status">{startScope(products, linked, locale).note}</p> : null}
    <MissingVersion scope={scope} canManageSources={canManageSources} onOpen={onOpen} />
    {answer.busy && !answer.current ? <LoadingState label={text(locale, "relationships", "Beziehungen")} rows={4} /> : null}
    {error ? <p role="alert">{error}{" "}
      {product && version ? <button type="button" className="admin-panel__action-btn" onClick={answer.retry}>{text(locale, "Try again", "Erneut versuchen")}</button> : null}
    </p> : null}
    <RelationshipResults answer={answer} status={status} filter={filter} entity={entity} showUnsourced={showUnsourced}
      onShowUnsourced={() => setShowUnsourced(true)} onSelectEntity={onSelectEntity} onResetFilter={onResetFilter} />
  </section>;
}

function RelationshipOptions({ scope }: { scope: RelationshipScope }) {
  const locale = useLocale();
  const { products, product, version, changesOnly, choose, chooseChangesOnly } = scope;
  return <div className="knowledge-explore__options" role="group" aria-label={text(locale, "Relationship options", "Beziehungsoptionen")}>
    <label className="admin-panel__field">
      <span>{text(locale, "Product", "Produkt")}</span>
      <select className="admin-panel__input" value={product}
        onChange={(event) => choose(event.target.value, latestVersion(products, event.target.value))}>
        <option value="">{text(locale, "Choose a product", "Produkt auswählen")}</option>
        {Object.keys(products).sort().map((name) => <option key={name}>{name}</option>)}
      </select>
    </label>
    <label className="admin-panel__field">
      <span>{text(locale, "Up to version", "Bis Version")}</span>
      <select className="admin-panel__input" value={version} disabled={!product}
        onChange={(event) => choose(product, event.target.value)}>
        <option value="">{text(locale, "Choose a version", "Version auswählen")}</option>
        {versionsOf(products, product).map((value) => <option key={value}>{value}</option>)}
      </select>
    </label>
    <label className="admin-panel__checkbox">
      <input type="checkbox" checked={changesOnly} onChange={(event) => chooseChangesOnly(event.target.checked)} />
      {text(locale, "Only changes", "Nur Änderungen")}
    </label>
  </div>;
}

function MissingVersion({ scope, canManageSources, onOpen }: {
  scope: RelationshipScope; canManageSources?: boolean; onOpen: (tab: AdminTab) => void;
}) {
  const locale = useLocale();
  const missing = scope.productsLoaded ? missingVersionText(scope.products, scope.product, locale) : "";
  if (!missing) return null;
  return <EmptyLine text={missing}
    action={canManageSources ? { label: text(locale, "Open Sources", "Quellen öffnen"), onClick: () => onOpen("workspaceKnowledge") }
      : { label: text(locale, "Search documents", "Dokumente durchsuchen"), onClick: () => onOpen("knowledgeLibrary") }} />;
}

// What the page shows instead of an empty list when nothing has been extracted in this workspace: one line, one action.
function RelationshipsEmptyState({ status, hasVersions, onOpen, canManageSources, canManageChanges }: {
  canManageSources?: boolean; canManageChanges?: boolean;
  status: GraphStatus; hasVersions: boolean; onOpen: (tab: AdminTab) => void;
}) {
  const locale = useLocale();
  if (!status.readable) {
    return <EmptyLine text={text(locale, "Relationships are not available on this installation yet; Search works without them.", "Beziehungen sind hier noch nicht verfügbar. Die Suche funktioniert weiterhin.")}
      action={{ label: text(locale, "Search documents", "Dokumente durchsuchen"), onClick: () => onOpen("knowledgeLibrary") }} />;
  }
  const waiting = status.pending_revisions ? locale === "de" ? ` Ausstehende Dokumente · ${status.pending_revisions}.` : ` ${status.pending_revisions} documents are waiting for extraction.` : "";
  if (canManageChanges && hasVersions && status.extractable) {
    return <EmptyLine text={text(locale, `No relationships extracted in this workspace yet.${waiting}`, `Noch keine Beziehungen in diesem Workspace extrahiert.${waiting}`)}
      action={{ label: text(locale, "Open Changes", "Änderungen öffnen"), onClick: () => onOpen("knowledgeChanges") }} />;
  }
  return <EmptyLine text={text(locale, `No relationships extracted in this workspace yet.${waiting}`, `Noch keine Beziehungen in diesem Workspace extrahiert.${waiting}`)}
    action={canManageSources ? { label: text(locale, "Open Sources", "Quellen öffnen"), onClick: () => onOpen("workspaceKnowledge") }
        : { label: text(locale, "Search documents", "Dokumente durchsuchen"), onClick: () => onOpen("knowledgeLibrary") }} />;
}
