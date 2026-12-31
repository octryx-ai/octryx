import { NOT_GRANTED } from "../../../../features/workspaceKnowledge/connectorReasons";
import type { Locale } from "../../../../i18n/index";
import { reasonWords } from "./sourceRunText";

type Refused = { reason?: unknown; field?: unknown; connectionId?: unknown; connectionName?: unknown };

// A refused request in words. The fixed reason code decides the German text; a message without a code comes from the
// server or the browser and is shown as it is.
export function requestErrorText(locale: Locale, error: unknown): string {
  const message = error instanceof Error ? error.message : String((error as { message?: unknown } | null)?.message ?? error);
  const refused = (error && typeof error === "object" ? error : {}) as Refused;
  if (locale === "en" || typeof refused.reason !== "string" || !refused.reason) return message;
  if (refused.reason === NOT_GRANTED) {
    const name = typeof refused.connectionName === "string" && refused.connectionName ? `Die Verbindung „${refused.connectionName}“` : "Diese Verbindung";
    return refused.connectionId
      ? `${name} ist für diesen Workspace nicht freigegeben. Unter Admin › Verbindungen freigeben: diesen Workspace unter Workspaces ankreuzen.`
      : `${name} ist für diesen Workspace nicht freigegeben. Ein Plattform-Admin muss sie für diesen Workspace freigeben.`;
  }
  const field = typeof refused.field === "string" && refused.field ? ` (${refused.field})` : "";
  return `Abgelehnt${field}: ${reasonWords(locale, refused.reason)}.`;
}
