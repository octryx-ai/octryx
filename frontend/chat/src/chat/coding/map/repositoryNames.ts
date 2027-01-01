// Short repository labels that stay distinct on a card. The full name is always kept next to the short one.
export type NamedRepository = { id: string; name: string };
export type RepositoryLabel = { short: string; full: string };
export type RepositoryLabels = ReadonlyMap<string, RepositoryLabel>;

/** About what one line of a map card shows. */
const LABEL_LENGTH = 24;
const ID_LENGTH = 8;

/** The shortest ending from the start of a word that no other name ends with. A bare number says too little. */
function uniqueEnding(name: string, names: string[]): string {
  const starts = [...name.matchAll(/[\s/\\._:-]+/g)].map((match) => (match.index ?? 0) + match[0].length).reverse();
  for (const start of starts) {
    const ending = name.slice(start);
    const leaf = name.split("/").at(-1) ?? name;
    if (name.includes("/") && ending.length < leaf.length && !/[-_.]/.test(ending)) continue;
    if (/\p{L}/u.test(ending) && !names.some((other) => other !== name && other.endsWith(ending))) return ending;
  }
  return name;
}

// Cutting only the end would hide the difference between long names.
const cutMiddle = (label: string) => (label.length <= LABEL_LENGTH ? label
  : `${label.slice(0, LABEL_LENGTH / 2 - 1)}…${label.slice(-LABEL_LENGTH / 2)}`);

function shortNames(names: string[]): Map<string, string> {
  if (names.length < 2) return new Map(names.map((name) => [name, name]));
  const endings = names.map((name) => uniqueEnding(name, names));
  const cut = endings.map(cutMiddle);
  return new Map(names.map((name, index) => [name, cut.filter((label) => label === cut[index]).length > 1 ? endings[index] : cut[index]]));
}

function idLength(ids: string[]): number {
  const longest = Math.max(...ids.map((id) => id.length));
  let length = ID_LENGTH;
  while (length < longest && new Set(ids.map((id) => id.slice(0, length))).size < ids.length) length += 1;
  return length;
}

export function repositoryLabels(repositories: NamedRepository[]): RepositoryLabels {
  const byName = new Map<string, string[]>();
  repositories.forEach(({ id, name }) => {
    const ids = byName.get(name || id) ?? [];
    if (!ids.includes(id)) byName.set(name || id, [...ids, id]);
  });
  const short = shortNames([...byName.keys()]);
  const labels = new Map<string, RepositoryLabel>();
  byName.forEach((ids, name) => {
    const label = short.get(name) ?? name;
    const length = idLength(ids);
    // Equal names differ only by their identifier, so it comes first and is never cut off.
    ids.forEach((id) => labels.set(id, ids.length === 1 ? { short: label, full: name }
      : { short: `${id.slice(0, length)} · ${label}`, full: `${name} (${id})` }));
  });
  return labels;
}

export const labelOf = (labels: RepositoryLabels, id: string): RepositoryLabel => labels.get(id) ?? { short: id, full: id };
