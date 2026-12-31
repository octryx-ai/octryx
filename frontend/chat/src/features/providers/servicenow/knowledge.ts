import { splitKeys, type ProviderKnowledge } from "../knowledgeTypes";
import type { ScopeResult } from "../knowledgeTypes";
import type { FormState, RecordTable } from "../../workspaceKnowledge/connectorFormTypes";

export const tables: RecordTable[] = ["incident", "problem"];
const SYS_ID = /^[0-9a-f]{32}$/;
// Every encoded-query segment starts with a (lowercase) field name, or with OR and a field name; see
// servicenow_scope.validate_encoded_query.
const CONDITION = /^[a-z][a-z0-9_.]*/;
const OR_CONDITION = /^OR[a-z][a-z0-9_.]*/;
// eslint-disable-next-line no-control-regex
const CONTROL_CHARS = /[\u0000-\u001f\u007f]/;
const MAX_SCOPE_KEYS = 20;
const MAX_QUERY_CHARS = 500;
function encodedQueryProblem(raw: string, label: string): string | null {
  const query = raw.trim();
  if (!query) return null;
  if (query.length > MAX_QUERY_CHARS || CONTROL_CHARS.test(query)) return `The ${label} is at most ${MAX_QUERY_CHARS} characters on one line.`;
  if (query.toLowerCase().includes("javascript:")) return `The ${label} may not contain javascript: values.`;
  const segments = query.split("^");
  const bad = segments.find((segment, index) => !CONDITION.test(segment) && !(index > 0 && OR_CONDITION.test(segment)));
  if (bad === undefined) return null;
  return `The ${label} can only narrow the scope: every ^ part starts with a lowercase field name (or OR and a field `
    + `name after the first part); NQ, EQ, ORDERBY, GROUPBY, RLQUERY, SUBQUERY and empty parts are refused.`;
}

function servicenowScope(form: FormState): ScopeResult {
  const bases = splitKeys(form.knowledgeBases, (key) => key.toLowerCase());
  if (bases.length > MAX_SCOPE_KEYS) return { problem: `Enter at most ${MAX_SCOPE_KEYS} knowledge bases.` };
  const badBase = bases.find((base) => !SYS_ID.test(base));
  if (badBase) return { problem: `“${badBase}” is not a knowledge base sys_id (32 hexadecimal characters).` };
  const tables = [...form.tables].sort();
  if (!bases.length && !tables.length) return { problem: "Choose at least one knowledge base or record table." };
  const articleQuery = form.articleQuery.trim();
  const recordQuery = form.recordQuery.trim();
  if (articleQuery && !bases.length) return { problem: "An article filter needs at least one knowledge base." };
  if (recordQuery && !tables.length) return { problem: "A record filter needs at least one record table." };
  const problem = encodedQueryProblem(articleQuery, "article filter") ?? encodedQueryProblem(recordQuery, "record filter");
  if (problem) return { problem };
  return {
    scope: { knowledge_bases: bases, tables, article_query: articleQuery || null, record_query: recordQuery || null },
  };
}


const knowledge: ProviderKnowledge = {
  kind: "servicenow", label: "ServiceNow",
  nouns: ["article or record", "articles and records"], nounsDe: ["Artikel oder Eintrag", "Artikel und Einträge"],
  hint: "The connector reads through this Workspace's own ServiceNow connection (URL and credential under Connectors, "
      + "active for this Workspace) and only tables in its allowed tables (kb_knowledge for articles). It syncs published, "
      + "active articles of the knowledge bases and the chosen records. A filter is an encoded query that can only narrow "
      + "that scope; the connector adds the order itself. Articles need the document parser sandbox.",
  validate: servicenowScope,
  initial: (scope) => ({
    knowledgeBases: (scope.knowledge_bases ?? []).join(", "),
    tables: (scope.tables ?? []).filter((table): table is RecordTable => tables.includes(table as RecordTable)),
    articleQuery: scope.article_query ?? "", recordQuery: scope.record_query ?? "",
  }),
  stored: (scope) => ({
    knowledge_bases: scope.knowledge_bases ?? [], tables: scope.tables ?? [],
    article_query: scope.article_query ?? null, record_query: scope.record_query ?? null,
  }),
  summary(scope, german) {
    const count = scope.knowledge_bases?.length ?? 0;
    const noun = german ? (count === 1 ? "Wissensdatenbank" : "Wissensdatenbanken") : (count === 1 ? "knowledge base" : "knowledge bases");
    return [count ? `${count} ${noun}` : "", (scope.tables ?? []).join(", ")].filter(Boolean).join(" · ");
  },
};
export default knowledge;
