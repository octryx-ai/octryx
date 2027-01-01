import { splitKeys, type ProviderKnowledge } from "../knowledgeTypes";
import { PAGE_TREE_REASON_TEXT, SPACE_KEY, pageTreesProblem, storedPageTrees } from "./pageTree";

const SPACE_IN_URL = /\/spaces\/(~?[A-Za-z0-9_]{1,64})(?:[/?#]|$)/;

export function spaceKeyFromUrl(value: string): string | null {
  if (!/^https?:\/\//i.test(value.trim())) return null;
  return SPACE_IN_URL.exec(value.trim())?.[1] ?? null;
}


const knowledge: ProviderKnowledge = {
  kind: "confluence", label: "Confluence", sourceName: "Confluence",
  nouns: ["page", "pages"], nounsDe: ["Seite", "Seiten"],
  hint: "The connector reads through this Workspace's own Confluence connection (URL and credential "
    + "under Connectors, active for this Workspace) and only inside its allowed spaces.",
  reasons: PAGE_TREE_REASON_TEXT, spaceKey: spaceKeyFromUrl,
  refusal(reason, field, message) {
    if (reason === "scope_not_allowed") return `Not saved: ${message}. Every space, and the space of every page tree, must be one of the `
      + "connection's allowed spaces (Confluence connector settings).";
    return field === "page_trees" || reason in PAGE_TREE_REASON_TEXT ? `Not saved: ${message}.` : null;
  },
  initial(scope) {
    const pageTrees = storedPageTrees(scope);
    return { keys: (scope.spaces ?? []).join(", "), scopeMode: pageTrees.length ? "trees" : "spaces", pageTrees };
  },
  stored(scope) {
    const trees = storedPageTrees(scope);
    return { spaces: scope.spaces ?? [], ...(trees.length ? { page_trees: trees } : {}) };
  },
  validate(form) {
    const keys = splitKeys(form.keys, (key) => key);
    if ((!keys.length && form.scopeMode !== "trees") || keys.length > 20) return { problem: "Enter 1 to 20 space keys." };
    const badKey = keys.find((key) => !SPACE_KEY.test(key));
    if (badKey) {
      const fromUrl = spaceKeyFromUrl(badKey);
      return { problem: fromUrl ? `“${badKey}” is a page address, not a space key. Its space key is ${fromUrl}: enter ${fromUrl}.`
        : `“${badKey}” is not a valid Confluence space key.` };
    }
    if (form.scopeMode !== "trees") return { scope: { spaces: keys } };
    const problem = pageTreesProblem(form.pageTrees, keys);
    return problem ? { problem } : { scope: { spaces: keys, page_trees: form.pageTrees } };
  },
  summary(scope, german) {
    const count = storedPageTrees(scope).length;
    const noun = german ? (count === 1 ? "Seitenbaum" : "Seitenbäume") : (count === 1 ? "page tree" : "page trees");
    return [(scope.spaces ?? []).join(", "), count ? `${count} ${noun}` : ""].filter(Boolean).join(" · ");
  },
};
export default knowledge;
