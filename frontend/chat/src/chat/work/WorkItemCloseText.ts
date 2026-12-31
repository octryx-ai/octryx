import { resultingStatus } from "./workItemClose";
import type { Locale } from "../../i18n/index";
import { isNativeSource } from "./incident/workSourceModel";
import {
  closeRefusalText, closeResultText, closeWhereText, writeBackKnown, type WorkItemCloseResult,
} from "./workItemClose";
import type { WorkItem } from "./workItemTypes";
import { germanSource } from "./WorkItemDetailText";

const REFUSALS_DE: Record<string, string> = {
  scope_not_allowed: "Das Zurückschreiben darf das Projekt dieses Vorgangs nicht ändern. Er wurde nicht geschlossen.",
  write_back_not_configured: "Das Zurückschreiben in die Quelle ist nicht eingerichtet. Der Vorgang wurde dort nicht geschlossen.",
  write_back_failed: "Die Quelle hat die Änderung abgelehnt. Der Vorgang wurde nicht geschlossen.",
};

export function closeWhere(locale: Locale, item: WorkItem): string {
  if (locale !== "de") return closeWhereText(item);
  const key = item.source_key;
  if (isNativeSource(item.source_type)) return `Schließt ${key}.`;
  const { nominative, dative } = germanSource(item.source_type);
  const writeBack = writeBackKnown(item);
  if (writeBack === true) return `Schließt ${key} in ${dative}.`;
  if (writeBack === false) return `Schließt ${key} nur hier; ${nominative} wird nicht geändert.`;
  return `Schließt ${key} in ${dative}, wenn das Zurückschreiben dafür eingerichtet ist; sonst nur hier, und ${nominative} wird nicht geändert.`;
}

export function closeResult(locale: Locale, item: WorkItem, result: WorkItemCloseResult): string {
  if (locale !== "de") return closeResultText(item, result);
  const key = result.source_key || item.source_key;
  const { nominative, dative } = germanSource(item.source_type);
  if (result.mode === "already_closed") return `${key} war bereits geschlossen.`;
  if (result.mode === "source_transition") {
    const status = resultingStatus(result) || result.source_status;
    return `${key} in ${dative} geschlossen${status ? ` (jetzt „${status}“)` : ""}.`;
  }
  if (isNativeSource(item.source_type)) return `${key} geschlossen.`;
  return `${key} hier geschlossen; ${nominative} wurde nicht geändert.`;
}

export function closeRefusal(locale: Locale, failure: unknown, sourceType?: string | null): string {
  if (locale !== "de") return closeRefusalText(failure, sourceType);
  const code = (failure as { code?: unknown } | null)?.code;
  if (code === "transition_not_available") {
    const name = germanSource(sourceType).nominative;
    return `${name.charAt(0).toUpperCase()}${name.slice(1)} bietet für diesen Vorgang keinen Übergang in einen erledigten Status an. Er wurde nicht geschlossen.`;
  }
  if (typeof code === "string" && REFUSALS_DE[code]) return REFUSALS_DE[code];
  return failure instanceof Error && failure.message ? failure.message : "Der Vorgang konnte nicht geschlossen werden.";
}
