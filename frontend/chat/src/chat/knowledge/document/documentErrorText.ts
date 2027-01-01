import type { Locale } from "../../../i18n/index";

const messages = new Map([
  ["workspace_not_found", "Dieser Arbeitsbereich ist für dich nicht verfügbar."],
  ["revision_not_found", "Diese Version existiert nicht mehr oder ist für dich nicht sichtbar."],
  ["original_not_stored", "Für diese Version wurde kein Original gespeichert."],
  ["original_object_missing", "Das Original dieser Version fehlt im Speicher."],
  ["original_location_mismatch", "Das Original dieser Version liegt ausserhalb dieser Installation."],
  ["original_not_displayable", "Lade das Original herunter, um es zu öffnen."],
]);

export function documentErrorText(locale: Locale, error: { code: string | null; message: string }): string {
  if (locale === "en") return error.message;
  return messages.get(error.code ?? "") ?? "Das Original konnte nicht geladen werden. Versuche es erneut.";
}
