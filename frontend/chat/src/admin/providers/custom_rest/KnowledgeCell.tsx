import { restKnowledgeFormOf } from "../../../features/workspaceKnowledge/rest/restSourceForm";
import type { SourceConnector } from "../../../features/workspaceKnowledge/connectorTypes";
import { text, useLocale } from "../../../i18n/index";

const WRAP = { overflowWrap: "anywhere" } as const;

function FilterLine({ label, value }: { label: string; value: string | null | undefined }) {
  return value ? <div className="admin-panel__muted" style={WRAP}>{label} <code>{value}</code></div> : null;
}

// A Custom REST source: the API and its operations, the role it reads as, the mapping and who finds the items.
export function Cell({ connector }: { connector: SourceConnector }) {
  const locale = useLocale();
  const form = restKnowledgeFormOf(connector.scope);
  const mapping = Object.entries(form.mapping).filter(([, path]) => path).map(([name, path]) => `${name} ← ${path}`).join(", ");
  const detailParam = form.detailParam || text(locale, "its path argument", "ihr Pfadargument");
  return (
    <>
      <div style={WRAP}>API <code>{form.definition}</code> · {text(locale, "list", "Liste")} <code>{form.operation}</code></div>
      {form.detailOperation ? <FilterLine label={text(locale, "Content from", "Inhalt aus")} value={`${form.detailOperation} (${detailParam})`} /> : null}
      {form.contentFrom === "field" ? <FilterLine label={text(locale, "Content field", "Inhaltsfeld")} value={form.contentPath} /> : null}
      <FilterLine label={text(locale, "Read as", "Gelesen als")} value={form.role || null} />
      <FilterLine label={text(locale, "Mapping", "Zuordnung")} value={mapping} />
      <div className="admin-panel__muted">
        {form.visibility === "workspace" ? text(locale, "Visible to everyone in the Workspace", "Für alle im Workspace sichtbar")
          : text(locale, "Restricted by grant", "Durch Berechtigung eingeschränkt")}
      </div>
    </>
  );
}
