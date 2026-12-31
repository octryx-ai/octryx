import type { PolicyItem } from "../../../features/policyEngine/policyCatalogModel";

export type PolicyScope = { source: string; change: string };
export const ALL_POLICIES: PolicyScope = { source: "", change: "" };

export const inPolicyScope = (item: PolicyItem, scope: PolicyScope): boolean =>
  (!scope.source || item.source === scope.source) && (!scope.change || item.change === scope.change);
