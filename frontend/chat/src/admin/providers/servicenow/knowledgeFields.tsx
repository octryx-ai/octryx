import type { ScopeProps } from "../../../features/providers/knowledgeTypes";
import type { SourceConnector } from "../../../features/workspaceKnowledge/connectorTypes";
import { KnowledgeFormField } from "../../components/workspaceKnowledge/KnowledgeFormField";
import { text, useLocale } from "../../../i18n/index";
import { tables as SERVICENOW_TABLES } from "../../../features/providers/servicenow/knowledge";
import type { RecordTable } from "../../../features/workspaceKnowledge/connectorFormTypes";

const WRAP = { overflowWrap: "anywhere" } as const;
const TABLE_LABEL: Record<RecordTable, string> = { incident: "Incidents", problem: "Problems" };
const CHECKBOX_LABEL = { display: "flex", alignItems: "center", gap: "0.35rem" } as const;

export function Fields({ form, set }: ScopeProps) {
  const toggleTable = (table: RecordTable, checked: boolean) =>
    set({ tables: checked ? [...form.tables.filter((item) => item !== table), table] : form.tables.filter((item) => item !== table) });
  return (
    <>
      <KnowledgeFormField label="Knowledge bases (sys_ids, comma separated)">
        <input className="admin-panel__input" aria-label="Knowledge bases" value={form.knowledgeBases}
          placeholder="Knowledge base sys_ids (optional), comma separated"
          onChange={(event) => set({ knowledgeBases: event.target.value })} />
      </KnowledgeFormField>
      <KnowledgeFormField label="Article filter">
        <input className="admin-panel__input" aria-label="Article filter" value={form.articleQuery}
          disabled={!form.knowledgeBases.trim()}
          placeholder="Optional article filter (encoded query), e.g. kb_category=0f1e…^short_descriptionLIKEfailover"
          onChange={(event) => set({ articleQuery: event.target.value })} />
      </KnowledgeFormField>
      <div style={{ display: "flex", flexWrap: "wrap", gap: "1rem", alignItems: "center" }}>
        <span className="admin-panel__muted">Record tables</span>
        {SERVICENOW_TABLES.map((table) => (
          <label key={table} className="admin-panel__muted" style={CHECKBOX_LABEL}>
            <input type="checkbox" checked={form.tables.includes(table)}
              onChange={(event) => toggleTable(table, event.target.checked)} />
            {TABLE_LABEL[table]} (<code>{table}</code>)
          </label>
        ))}
      </div>
      <KnowledgeFormField label="Record filter">
        <input className="admin-panel__input" aria-label="Record filter" value={form.recordQuery}
          disabled={!form.tables.length}
          placeholder="Optional record filter (encoded query), e.g. state=7^assignment_group=a1b2…"
          onChange={(event) => set({ recordQuery: event.target.value })} />
      </KnowledgeFormField>
    </>
  );
}

function FilterLine({ label, value }: { label: string; value: string | null | undefined }) {
  return value ? <div className="admin-panel__muted" style={WRAP}>{label} <code>{value}</code></div> : null;
}

export function Cell({ connector }: { connector: SourceConnector }) {
  const locale = useLocale();
  const { knowledge_bases: bases, tables, article_query: articles, record_query: records } = connector.scope;
  return (
    <>
      {bases?.length ? (
        <div style={WRAP}>{text(locale, "Knowledge bases", "Wissensdatenbanken")} <code>{bases.map((base) => base.slice(0, 8)).join(", ")}</code>
          <span className="admin-panel__muted"> ({bases.length})</span></div>
      ) : null}
      <FilterLine label={text(locale, "Article filter", "Artikelfilter")} value={articles} />
      {tables?.length ? <div>{text(locale, "Tables", "Tabellen")} <code>{tables.join(", ")}</code></div> : null}
      <FilterLine label={text(locale, "Record filter", "Eintragsfilter")} value={records} />
    </>
  );
}
