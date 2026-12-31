import { formatLocaleNumber, text, type Locale } from "../../../i18n/index";

export type ExpandNote = {
  kind: "expanding" | "nothing" | "added";
  name: string;
  count?: number;
  truncated?: boolean;
};

export function expandNoteText(note: ExpandNote | null, locale: Locale = "en"): string {
  if (!note) return "";
  const name = note.name || text(locale, "this entity", "diese Entität");
  if (note.kind === "expanding") return text(locale, `Expanding ${name}…`, `${name} wird erweitert…`);
  if (note.kind === "nothing") return text(locale, `Nothing new around ${name}`, `Nichts Neues um ${name}`);
  const count = formatLocaleNumber(locale, note.count ?? 0);
  return text(locale, `${count} new around ${name}`, `${count} neu um ${name}`)
    + (note.truncated ? text(locale, " · expand again for more", " · für mehr erneut erweitern") : "");
}
