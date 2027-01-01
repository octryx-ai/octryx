// The endpoint reports documents without a version as "" and sorts versions as text, so both are settled here.
export type ProductVersions = Record<string, string[]>;

// The same order the server compares versions in (`version_key`): numeric parts, any other part counts as 0.
function versionKey(version: string): number[] {
  return version.replace(/^v(?=\d)/i, "").split(".").map((part) => (/^\d+$/.test(part) ? Number(part) : 0));
}

function compareKeys(a: number[], b: number[]): number {
  for (let index = 0; index < Math.min(a.length, b.length); index += 1) {
    if (a[index] !== b[index]) return a[index] - b[index];
  }
  return a.length - b.length;
}

const isNumeric = (version: string) => /^v?\d+(\.\d+)*$/i.test(version);

// On equal keys a plain release follows a tagged one ("2.0-rc1" before "2.0"); the text decides the rest.
export function compareVersions(a: string, b: string): number {
  return compareKeys(versionKey(a), versionKey(b)) || Number(isNumeric(a)) - Number(isNumeric(b)) || (a < b ? -1 : Number(a > b));
}

export function versionsOf(products: ProductVersions, product: string): string[] {
  if (!Object.keys(products).includes(product)) return [];
  return Array.from(new Set(products[product].map((version) => version.trim()).filter(Boolean))).sort(compareVersions);
}

export function latestVersion(products: ProductVersions, product: string): string {
  return versionsOf(products, product).at(-1) ?? "";
}

/** The first product, by name, that has a usable version; "" when none has. */
export function firstVersionedProduct(products: ProductVersions): string {
  return Object.keys(products).sort().find((product) => versionsOf(products, product).length > 0) ?? "";
}

/** The newest version that leaves something between itself and `to`; the server calls any other range empty. */
export function versionBefore(versions: string[], to: string): string {
  const upper = versionKey(to);
  return versions.filter((version) => {
    const lower = versionKey(version);
    return compareKeys(upper.slice(0, lower.length), lower) > 0;
  }).at(-1) ?? "";
}
