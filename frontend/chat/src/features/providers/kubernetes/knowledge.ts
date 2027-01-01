import { splitKeys, type ProviderKnowledge, type ScopeResult } from "../knowledgeTypes";
import type { FormState } from "../../workspaceKnowledge/connectorFormTypes";

const CLUSTER = /^[A-Za-z0-9][A-Za-z0-9._:@/-]{0,127}$/;
const NAMESPACE = /^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$/;
const MAX_NAMESPACES = 50;

function kubernetesScope(form: FormState): ScopeResult {
  const cluster = form.cluster.trim();
  if (!CLUSTER.test(cluster)) {
    return { problem: "Enter the cluster name a Kubernetes connection is bound to (letters, digits and . _ : @ / -)." };
  }
  const namespaces = splitKeys(form.namespaces, (key) => key);
  if (namespaces.length > MAX_NAMESPACES) return { problem: `Enter at most ${MAX_NAMESPACES} namespaces.` };
  const bad = namespaces.find((name) => !NAMESPACE.test(name));
  if (bad) return { problem: `“${bad}” is not a Kubernetes namespace name.` };
  return { scope: { cluster, namespaces } };
}

const knowledge: ProviderKnowledge = {
  kind: "kubernetes", position: 20, label: "Kubernetes inventory",
  nouns: ["item", "items"], nounsDe: ["Eintrag", "Einträge"],
  hint: "The connector reads one cluster through the Kubernetes connection bound to it (or this Workspace's own "
      + "Kubernetes entry with an API URL and token), read-only: the namespaces (only the connection's allowed ones; "
      + "empty: all) with their deployments, replica counts and container images, one inventory per namespace. "
      + "The structured graph's operations layer builds clusters, namespaces, deployments and images from it.",
  initial: (scope) => ({ cluster: scope.cluster ?? "", namespaces: (scope.namespaces ?? []).join(", ") }),
  stored: (scope) => ({ cluster: scope.cluster ?? "", namespaces: scope.namespaces ?? [] }),
  validate: kubernetesScope,
  summary: (scope) => [`Cluster ${scope.cluster ?? "?"}`, (scope.namespaces ?? []).join(", ")].filter(Boolean).join(" · "),
};
export default knowledge;
