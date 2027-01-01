import type { ProviderKnowledge, ScopeResult } from "../knowledgeTypes";
import type { FormState } from "../../workspaceKnowledge/connectorFormTypes";
import { restKnowledgeFormOf } from "../../workspaceKnowledge/rest/restSourceForm";
import { restKnowledgeBody, restKnowledgeProblems, storedRestBody } from "../../workspaceKnowledge/rest/restSourceRules";

function restScope(form: FormState): ScopeResult {
  const problems = Object.values(restKnowledgeProblems(form.rest, [], true));
  return problems.length ? { problem: problems[0] } : { scope: restKnowledgeBody(form.rest) };
}

const knowledge: ProviderKnowledge = {
  kind: "custom_rest", position: 30, label: "REST API", pinnable: false,
  nouns: ["item", "items"], nounsDe: ["Eintrag", "Einträge"],
  hint: "The source reads one list operation of a REST API through its connection, as the role you pick: that role's "
      + "grant decides what is read, and by default the grants also decide who finds each item.",
  initial: (scope) => ({ rest: restKnowledgeFormOf(scope) }),
  stored: (scope) => storedRestBody(scope),
  validate: restScope,
  summary(scope, german) {
    return [scope.definition, scope.operation].filter((part) => typeof part === "string" && part).join(" · ")
      + (typeof scope.role === "string" && scope.role ? ` ${german ? "als" : "as"} ${scope.role}` : "");
  },
};
export default knowledge;
