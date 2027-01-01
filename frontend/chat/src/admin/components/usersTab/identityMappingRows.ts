import { text as t, type Locale } from "../../../i18n/index";

export type MappingRow = { external: string; targets: string[] };

export function mappingRows(value: Record<string, string[]> | null | undefined): MappingRow[] {
  return Object.entries(value || {}).map(([external, targets]) => ({ external, targets: [...(targets || [])] }));
}

export function mappingRecord(rows: MappingRow[]): Record<string, string[]> {
  const record: Record<string, string[]> = {};
  for (const row of rows) {
    const external = row.external.trim();
    const targets = row.targets.filter(Boolean);
    if (!external || !targets.length) continue;
    record[external] = [...new Set([...(record[external] ?? []), ...targets])];
  }
  return record;
}

/** What a half-filled row still needs; an empty row needs nothing and is not saved. */
export function mappingRowProblem(row: MappingRow, locale: Locale = "en"): string | null {
  if (!row.external.trim() && row.targets.length) return t(locale, "enter the external group name.", "Geben Sie den Namen der externen Gruppe ein.");
  if (row.external.trim() && !row.targets.length) return t(locale, "pick at least one local entry.", "Wählen Sie mindestens einen lokalen Eintrag.");
  return null;
}

export function mappingProblems(rows: MappingRow[], locale: Locale = "en"): string[] {
  return rows.flatMap((row, index) => {
    const problem = mappingRowProblem(row, locale);
    return problem ? [`${t(locale, "Row", "Zeile")} ${index + 1}: ${problem}`] : [];
  });
}
