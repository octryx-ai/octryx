import type { ScopeProps } from "../../../features/providers/knowledgeTypes";
import type { SourceConnector } from "../../../features/workspaceKnowledge/connectorTypes";
import { KnowledgeFormField } from "../../components/workspaceKnowledge/KnowledgeFormField";
import { text, useLocale } from "../../../i18n/index";
import { spaceKeyFromUrl } from "../../../features/providers/confluence/knowledge";
import { storedPageTrees } from "../../../features/providers/confluence/pageTree";
import { KnowledgeConfluenceScopeFields } from "../../components/workspaceKnowledge/KnowledgeConfluenceScopeFields";

const WRAP = { overflowWrap: "anywhere" } as const;
function SpaceKeyHelp({ keys }: { keys: string }) {
  const pasted = keys.split(/[\s,]+/).map((item) => ({ item, key: spaceKeyFromUrl(item) })).find((entry) => entry.key);
  if (!pasted) return null;
  return (
    <div className="admin-panel__hint" style={{ margin: 0 }} data-testid="space-key-help">
      The pasted address belongs to the space <code>{pasted.key}</code>; enter that key instead.
    </div>
  );
}

export function Fields({ form, set }: ScopeProps) {
  const keysInput = (
    <KnowledgeFormField label="Space keys">
      <input className="admin-panel__input" aria-label="Space keys"
        placeholder="Space keys: SPACE1, SPACE2"
        value={form.keys} onChange={(event) => set({ keys: event.target.value })} />
    </KnowledgeFormField>
  );
  return (
    <KnowledgeConfluenceScopeFields form={form} set={set}
      spaceKeysInput={<>{keysInput}<SpaceKeyHelp keys={form.keys} /></>} />
  );
}

export function Cell({ connector }: { connector: SourceConnector }) {
  const locale = useLocale();
  const trees = storedPageTrees(connector.scope);
  const keys = connector.scope.spaces ?? [];
  return <>
    {keys.length ? <div>{text(locale, "Spaces", "Bereiche")} <code>{keys.join(", ")}</code></div> : null}
    {trees.length ? (
      <div style={WRAP} data-testid="scope-page-trees">
        {text(locale, "Page trees", "Seitenbäume")} <code>{trees.map((tree) => `${tree.space_key} · ${tree.root_page_id}`).join(", ")}</code>
      </div>
    ) : null}
  </>;
}
