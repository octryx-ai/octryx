import { text, type Locale } from "../../i18n/index";
import { cardText } from "./classificationGerman";
import type { SeatMode, WorkspaceClassification } from "./dataClassificationTypes";

const SEAT_REASON_TEXT: Record<string, string> = {
  seat_mode_forbidden: "this Workspace does not allow them",
  codex_seat_mode_forbidden: "this Workspace does not allow Codex with a ChatGPT subscription",
  seat_requires_governed_routing: "this Workspace's policy requires governed routing",
  seat_classification_too_sensitive: "the data classification is too sensitive for them",
  seat_classification_unresolved: "no data classification is set",
  seat_classification_requires_governed_routing: "the classification policy requires governed routing for this level",
  policy_invalid: "the agent gateway policy of this Workspace is invalid",
};

export function seatReasonText(reason: string | null, locale: Locale = "en"): string {
  if (!reason) return cardText(locale, "they are not allowed here");
  const known = SEAT_REASON_TEXT[reason];
  return known ? cardText(locale, known) : text(locale, `refused (${reason})`, `abgelehnt (${reason})`);
}

const CLASSIFICATION_REASONS = new Set(["seat_classification_too_sensitive", "seat_classification_unresolved",
  "seat_classification_requires_governed_routing"]);
const SWITCH_INDEPENDENT_REASONS = new Set(["seat_requires_governed_routing", ...Array.from(CLASSIFICATION_REASONS)]);

function seatBlockReason(model: WorkspaceClassification): string | null {
  const effects = model.effects;
  if (!effects) return model.effective ? null : "seat_classification_unresolved";
  if (effects.seatModeAllowed !== false || !effects.seatModeReason) return null;
  return SWITCH_INDEPENDENT_REASONS.has(effects.seatModeReason) ? effects.seatModeReason : null;
}

export function seatToggleBlock(model: WorkspaceClassification, locale: Locale = "en"): string | null {
  const reason = seatBlockReason(model);
  if (!reason) return null;
  const why = seatReasonText(reason, locale);
  return text(locale, `Not available: ${why}.`, `Nicht verfügbar: ${why}.`);
}

/** A stored "allowed" switch can always be turned off, so only turning it on is disabled while seat is blocked. */
export function seatSwitchDisabled(model: WorkspaceClassification, seatMode: SeatMode | null): boolean {
  if (!model.canEdit || seatMode === null) return true;
  return seatMode !== "allowed" && seatBlockReason(model) !== null;
}

export function seatSwitchNote(model: WorkspaceClassification, seatMode: SeatMode | null, locale: Locale = "en"): string | null {
  const reason = seatBlockReason(model);
  if (!reason) return null;
  const why = seatReasonText(reason, locale);
  if (seatMode === "allowed") {
    return text(locale, `Stored as allowed, but blocked: ${why}. Turning it off is still possible.`,
      `Als erlaubt gespeichert, aber blockiert: ${why}. Ausschalten ist weiterhin möglich.`);
  }
  return text(locale, `Not available: ${why}.`, `Nicht verfügbar: ${why}.`);
}

export function seatClassificationRefusal(model: WorkspaceClassification | null): string | null {
  if (!model) return null;
  // An unclassified Workspace has no effects of its own: seat mode fails closed there (seat_policy).
  if (!model.effective) return "seat_classification_unresolved";
  const effects = model.effects;
  if (!effects || effects.seatModeAllowed !== false || !effects.seatModeReason) return null;
  return CLASSIFICATION_REASONS.has(effects.seatModeReason) ? effects.seatModeReason : null;
}
