/** The items whose texts contain every word of the term; an empty term keeps them all, in their order. */
export function filterByText<T>(items: T[], term: string, textsOf: (item: T) => Array<string | null | undefined>): T[] {
  const words = term.trim().toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return items;
  return items.filter((item) => {
    const content = textsOf(item).join("\n").toLowerCase();
    return words.every((word) => content.includes(word));
  });
}
