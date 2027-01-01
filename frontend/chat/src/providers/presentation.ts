import type { Presentation } from "./presentationTypes";
import { providerFacts } from "./installedFacts";

export function presentation<K extends Exclude<keyof Presentation, "catalog">>(key: K): NonNullable<Presentation[K]> {
  return Object.assign({}, ...providerFacts.map((pack) => pack.presentation?.[key]));
}

export const providerCatalog = providerFacts.flatMap((pack) => pack.presentation?.catalog ? [pack.presentation.catalog] : []);
export const providerNames: Record<string, string> = Object.fromEntries(
  Object.entries(presentation("families")).map(([key, family]) => [key, family.label]),
);
