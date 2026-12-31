export function citationPlace(citation: string, title: string): string {
  const prefix = `${title} (`;
  return citation.startsWith(prefix) && citation.endsWith(")") ? citation.slice(prefix.length, -1) : citation;
}

// The revision number is an internal counter, not something a reader looks up.
export function readableCitation(citation: string): string {
  return citation
    .replace(/\(rev \d+\)/g, "")
    .replace(/\brev \d+,\s*/g, "")
    .replace(/,\s*rev \d+\b/g, "")
    .replace(/\s{2,}/g, " ")
    .trim();
}

export function sectionPath(section: string, title: string): string {
  return section.startsWith(`${title} > `) ? section.slice(title.length + 3) : section;
}
