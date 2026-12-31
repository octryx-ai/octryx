import { firstVersionedProduct, latestVersion, versionsOf, type ProductVersions } from "../../../features/workspaceKnowledge/productVersions";
import type { ExploreScope } from "./exploreModel";

export type StartScope = { product: string; version: string; note: string };

// The linked product and version when they exist here, else the first product that has a version, at its newest one.
// Every departure from the link, and every product passed over, is said openly.
export function startScope(products: ProductVersions, linked: ExploreScope, locale = "en"): StartScope {
  const names = Object.keys(products).sort();
  if (linked.product && names.includes(linked.product)) {
    const latest = latestVersion(products, linked.product);
    const known = versionsOf(products, linked.product).includes(linked.version);
    const note = linked.version && !known && latest
      ? locale === "de" ? `Die verlinkte Version „${linked.version}“ ist nicht verfügbar. Angezeigt wird ${latest}.`
      : `The linked version “${linked.version}” is not available. Showing ${latest} instead.` : "";
    return { product: linked.product, version: known ? linked.version : latest, note };
  }
  const product = firstVersionedProduct(products);
  const version = latestVersion(products, product);
  const gone = linked.product ? locale === "de" ? `Das verlinkte Produkt „${linked.product}“ ist nicht verfügbar.` : `The linked product “${linked.product}” is not available.` : "";
  if (!product) return { product, version, note: gone };
  if (gone) return { product, version, note: locale === "de" ? `${gone} Angezeigt wird ${product} ${version}.` : `${gone} Showing ${product} ${version} instead.` };
  const note = product === names[0] ? "" : locale === "de" ? `${product} ${version} ist das erste Produkt mit Versionsangabe.` : `Showing ${product} ${version}, the first product with a version.`;
  return { product, version, note };
}

/** Why no relationships can be asked for, or "" when a version can be chosen (or there is nothing to say yet). */
export function missingVersionText(products: ProductVersions, product: string, locale = "en"): string {
  if (locale === "de") {
    if (product) return versionsOf(products, product).length ? "" : `Für ${product} fehlt die Versionsangabe in den Quellen.`;
    if (firstVersionedProduct(products)) return "";
    return Object.keys(products).length ? "Kein Produkt hat eine Versionsangabe. Ergänzen Sie eine Version in den Quellen."
      : "Für Beziehungen werden Dokumente mit Produkt und Version benötigt.";
  }
  if (product) {
    return versionsOf(products, product).length ? ""
      : `No document of ${product} carries a version, so its relationships cannot be listed. Add a version to its sources.`;
  }
  if (firstVersionedProduct(products)) return "";
  return Object.keys(products).length ? "No product in this workspace has a version yet. Add a version to its sources."
    : "Relationships are read from documents that carry a product and version.";
}
