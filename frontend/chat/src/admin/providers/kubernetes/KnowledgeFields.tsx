import type { ScopeProps as Props } from "../../../features/providers/knowledgeTypes";
import { KnowledgeFormField } from "../../components/workspaceKnowledge/KnowledgeFormField";
import type { SourceConnector } from "../../../features/workspaceKnowledge/connectorTypes";
import { text, useLocale } from "../../../i18n/index";

const WRAP = { overflowWrap: "anywhere" } as const;

export function KubernetesFields({ form, set }: Props) {
  return (
    <>
      <KnowledgeFormField label="Cluster">
        <input className="admin-panel__input" aria-label="Cluster" value={form.cluster}
          placeholder="Cluster (the name a Kubernetes connection is bound to)"
          onChange={(event) => set({ cluster: event.target.value })} />
      </KnowledgeFormField>
      <KnowledgeFormField label="Namespaces">
        <input className="admin-panel__input" aria-label="Namespaces" value={form.namespaces}
          placeholder="Optional namespaces, comma separated (empty: every namespace the connection may read)"
          onChange={(event) => set({ namespaces: event.target.value })} />
      </KnowledgeFormField>
    </>
  );
}

export function Cell({ connector }: { connector: SourceConnector }) {
  const locale = useLocale();
  const namespaces = connector.scope.namespaces ?? [];
  return (
    <>
      <div>Cluster <code>{connector.scope.cluster ?? "?"}</code></div>
      <div style={WRAP}>Namespaces {namespaces.length ? <code>{namespaces.join(", ")}</code>
        : text(locale, "all the connection may read", "alle, die die Verbindung lesen darf")}</div>
    </>
  );
}
