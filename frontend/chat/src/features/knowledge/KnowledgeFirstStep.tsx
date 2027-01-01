import { providerKnowledge } from "../providers/installedKnowledge";
import { text, useLocale } from "../../i18n/index";
import { hasConnector } from "../connectors/connectorPresence";
import { useInstalledConnectors } from "../connectors/installedConnectors";

// The systems a company usually starts with; each is named only while its connector is installed.
const USUAL_FIRST = providerKnowledge.filter((item) => item.sourceName).map((item) => [item.kind, item.label] as const);

/** The first step of a workspace without documents: connect a source if one can be connected, otherwise upload. */
export function KnowledgeFirstStep({ mayAuthor, onConnect }: { mayAuthor: boolean; onConnect: () => void }) {
  const locale = useLocale();
  const installed = useInstalledConnectors();
  if (installed.status === "loading") return null;
  const names = USUAL_FIRST.filter(([key]) => hasConnector(installed, key)).map(([, label]) => label);
  const connectable = installed.native.some((entry) => entry.knowledge);
  const title = names.length
    ? text(locale, `First step: connect ${names.join(" or ")}`, `Erster Schritt – ${names.join(" oder ")} verbinden`)
    : connectable ? text(locale, "First step: connect a source", "Erster Schritt – eine Quelle verbinden")
      : text(locale, "First step: upload a document", "Erster Schritt – ein Dokument hochladen");
  return (
    <div className="knowledge-entry__first-step" data-testid="knowledge-first-step">
      <strong>{title}</strong>
      {connectable ? <ConnectStep names={names} mayAuthor={mayAuthor} onConnect={onConnect} />
        : <p>{mayAuthor
          ? text(locale, "Search finds and cites the documents you upload.", "Die Suche findet und zitiert die Dokumente, die Sie hochladen.")
          : text(locale, "This workspace has no sources yet. Ask a workspace admin to add documents.",
            "Dieser Workspace hat noch keine Quellen. Bitten Sie die Workspace-Administration, Dokumente hinzuzufügen.")}</p>}
    </div>
  );
}

function ConnectStep({ names, mayAuthor, onConnect }: { names: readonly string[]; mayAuthor: boolean; onConnect: () => void }) {
  const locale = useLocale();
  if (!mayAuthor) {
    return <p>{text(locale, `This workspace has no sources yet. Ask a workspace admin to connect ${names.join(" or ") || "one"}.`,
      `Dieser Workspace hat noch keine Quellen. Bitten Sie die Workspace-Administration, ${names.join(" oder ") || "eine Quelle"} zu verbinden.`)}</p>;
  }
  return <>
    <p>{names.length
      ? text(locale, "Knowledge syncs their pages and tickets, so search can cite them. You can also upload single documents.",
        "Wissen synchronisiert Seiten und Tickets, damit die Suche sie zitieren kann. Sie können auch einzelne Dokumente hochladen.")
      : text(locale, "Knowledge syncs its content, so search can cite it. You can also upload single documents.",
        "Wissen synchronisiert die Inhalte, damit die Suche sie zitieren kann. Sie können auch einzelne Dokumente hochladen.")}</p>
    <div className="knowledge-entry__actions">
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary"
        onClick={onConnect}>{text(locale, "Connect a source", "Quelle verbinden")}</button>
    </div>
  </>;
}
