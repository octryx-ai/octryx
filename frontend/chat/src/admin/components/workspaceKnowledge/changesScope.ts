import {
  firstVersionedProduct, latestVersion, versionBefore, versionsOf, type ProductVersions,
} from "../../../features/workspaceKnowledge/productVersions";
import { text } from "../../../i18n/index";
import type { Locale } from "../../../i18n/index";

/** What the person entered. A field that is absent was never touched; an empty one was cleared on purpose. */
export type EnteredScope = { product?: string; from?: string; to?: string };
export type ChangesScope = { product: string; from: string; to: string };

// Entered values always win; only untouched fields are suggested from the workspace's own products and versions.
export function changesScope(products: ProductVersions, entered: EnteredScope): ChangesScope {
  const product = entered.product ?? firstVersionedProduct(products);
  const name = product.trim();
  const to = entered.to ?? latestVersion(products, name);
  const from = entered.from ?? (to.trim() ? versionBefore(versionsOf(products, name), to.trim()) : "");
  return { product, from, to };
}

export type ScopeNote = { text: string; openSources: boolean };

/** Where the shown scope comes from, or what is missing. `products` is null until they are loaded. */
export function changesScopeNote(
  locale: Locale, products: ProductVersions | null, failed: boolean, entered: EnteredScope,
): ScopeNote | null {
  if (failed) {
    return { openSources: false, text: text(locale,
      "The products of this workspace could not be loaded. Enter a product and version by hand.",
      "Die Produkte dieses Workspace konnten nicht geladen werden. Produkt und Version von Hand eingeben.") };
  }
  if (!products) return null;
  const name = entered.product?.trim();
  if (name && Object.keys(products).includes(name) && !versionsOf(products, name).length) {
    return { openSources: true, text: text(locale,
      `No document of ${name} carries a version. Add one in Sources, or enter a version by hand.`,
      `Kein Dokument von ${name} hat eine Version. Unter Quellen eine hinzufügen oder die Version von Hand eingeben.`) };
  }
  const suggested = firstVersionedProduct(products);
  if (!suggested) {
    return { openSources: true, text: text(locale,
      "No product in this workspace has a version yet. Add one in Sources, or enter a product and version by hand.",
      "In diesem Workspace hat noch kein Produkt eine Version. Unter Quellen eine hinzufügen oder Produkt und Version von Hand eingeben.") };
  }
  if (entered.product !== undefined || entered.to !== undefined) return null;
  const scope = `${suggested} ${latestVersion(products, suggested)}`;
  return { openSources: false, text: text(locale, `Suggested from this workspace: ${scope}.`, `Vorschlag aus diesem Workspace: ${scope}.`) };
}
