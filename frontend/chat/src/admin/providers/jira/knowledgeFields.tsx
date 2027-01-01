import type { ScopeProps } from "../../../features/providers/knowledgeTypes";
import type { SourceConnector } from "../../../features/workspaceKnowledge/connectorTypes";
import { KnowledgeFormField } from "../../components/workspaceKnowledge/KnowledgeFormField";
import { text, useLocale } from "../../../i18n/index";

const WRAP = { overflowWrap: "anywhere" } as const;
function FilterLine({ label, value }: { label: string; value: string | null | undefined }) {
  return value ? <div className="admin-panel__muted" style={WRAP}>{label} <code>{value}</code></div> : null;
}

function ReleaseLine({ connector }: { connector: SourceConnector }) {
  const locale = useLocale();
  const sync = connector.release_sync;
  if (!sync || sync.state === "off") return null;
  if (sync.state === "needs_configuration") {
    return (
      <div className="admin-panel__muted">
        {text(locale, "Releases: needs configuration (no product mapped)", "Releases: Konfiguration nötig (kein Produkt zugeordnet)")}
      </div>
    );
  }
  const mapping = Object.entries(sync.products ?? {}).map(([key, product]) => `${key} → ${product}`).join(", ");
  return <div className="admin-panel__muted" style={WRAP}>Releases <code>{mapping}</code></div>;
}

export function Fields({ form, set }: ScopeProps) {
  const keysInput = (
    <KnowledgeFormField label="Project keys">
      <input className="admin-panel__input" aria-label="Project keys"
        placeholder="Project keys: PROJ1, PROJ2"
        value={form.keys} onChange={(event) => set({ keys: event.target.value })} />
    </KnowledgeFormField>
  );
  return (
    <>
      {keysInput}
      <KnowledgeFormField label="JQL filter">
        <input className="admin-panel__input" aria-label="JQL filter" value={form.jql}
          placeholder="Optional JQL filter, e.g. status = Done AND labels = runbook"
          onChange={(event) => set({ jql: event.target.value })} />
      </KnowledgeFormField>
    </>
  );
}

export function Cell({ connector }: { connector: SourceConnector }) {
  const locale = useLocale();
  const projects = connector.scope.project_keys ?? [];
  return <>
    {projects.length ? <div>{text(locale, "Projects", "Projekte")} <code>{projects.join(", ")}</code></div> : null}
    <FilterLine label="JQL" value={connector.scope.jql} />
    <ReleaseLine connector={connector} />
  </>;
}
