import { splitKeys, type ProviderKnowledge } from "../knowledgeTypes";
import { RELEASE_CODE_TEXT } from "../../workspaceKnowledge/jiraReleasesContract";

const PROJECT_KEY = /^[A-Z][A-Z0-9_]{0,49}$/;
const ORDER_BY = /\border\s+by\b/i;

const knowledge: ProviderKnowledge = {
  kind: "jira", label: "Jira", sourceName: "Jira", reasons: RELEASE_CODE_TEXT, releaseSync: {
    en: "Jira releases need a product for each project.", de: "Jira-Releases brauchen ein Produkt für jedes Projekt.",
  },
  nouns: ["issue", "issues"], nounsDe: ["Vorgang", "Vorgänge"],
  hint: "The connector reads through this Workspace's own Jira connection (URL and credential "
    + "under Connectors, active for this Workspace) and only inside its allowed projects. The filter narrows the projects, it never widens them.",
  initial: (scope) => ({ keys: (scope.project_keys ?? []).join(", "), jql: scope.jql ?? "", releases: scope.releases ?? null }),
  stored: (scope) => ({ project_keys: scope.project_keys ?? [], jql: scope.jql ?? null, releases: scope.releases ?? null }),
  validate(form) {
    const keys = splitKeys(form.keys, (key) => key.toUpperCase());
    if (!keys.length || keys.length > 20) return { problem: "Enter 1 to 20 project keys." };
    const badKey = keys.find((key) => !PROJECT_KEY.test(key));
    if (badKey) return { problem: `“${badKey}” is not a valid Jira project key.` };
    const jql = form.jql.trim();
    if (jql.length > 500 || ORDER_BY.test(jql)) {
      return { problem: "The JQL filter is at most 500 characters and may not contain ORDER BY (the connector owns the order)." };
    }
    return { scope: { project_keys: keys, jql: jql || null, releases: form.releases } };
  },
  summary: (scope, german) => [(scope.project_keys ?? []).join(", "), scope.jql ? (german ? "JQL-Filter" : "JQL filter") : ""]
    .filter(Boolean).join(" · "),
};
export default knowledge;
