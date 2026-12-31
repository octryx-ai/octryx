import type { KnowledgePackage } from "../../../features/workspaceKnowledge/workspaceKnowledgeTypes";

const countOf = (pkg: KnowledgePackage, state: string) => pkg.documents.filter((document) => document.state === state).length;
const sources = (count: number, kind: string) => `${count} ${kind} source${count === 1 ? "" : "s"}`;

export const openReviews = (pkg: KnowledgePackage) => countOf(pkg, "proposed");

export function sortPackages(list: KnowledgePackage[]): KnowledgePackage[] {
  return [...list].sort((a, b) => Number(openReviews(b) > 0) - Number(openReviews(a) > 0));
}

export const packageStates = (list: KnowledgePackage[]) => Array.from(new Set(list.map((pkg) => pkg.state))).sort();

export function packageReadiness(pkg: KnowledgePackage): { canApprove: boolean; text: string } {
  const accepted = countOf(pkg, "accepted");
  const proposed = openReviews(pkg);
  const settled = proposed + countOf(pkg, "rejected") + countOf(pkg, "ingested");
  const unfinished = pkg.documents.length - settled - accepted;
  const parts = [accepted ? `${sources(accepted, "accepted")} will be ingested when you approve.`
    : "No accepted source is waiting for ingestion."];
  if (proposed) parts.push(`${sources(proposed, "proposed")} stay${proposed === 1 ? "s" : ""} out until you accept ${proposed === 1 ? "it" : "them"}.`);
  if (unfinished) parts.push(`${sources(unfinished, "other")}: see the state in the catalog.`);
  return { canApprove: accepted + unfinished > 0, text: parts.join(" ") };
}

export const packageButtonId = (id: string) => `knowledge-package-${id}`;
