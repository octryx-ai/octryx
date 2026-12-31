import { text } from "../../../i18n/index";
import type { Locale } from "../../../i18n/index";
import type { EpisodePolicySwitch } from "./episodePolicy";

const GERMAN_SWITCHES: Record<string, { label: string; explanation: string }> = {
  accept_session_episodes: {
    label: "Sitzungsepisoden annehmen",
    explanation: "Plattform- und CLI-Sitzungen dieses Workspace dürfen Gelerntes als belegte Episode zurückgeben. Aus: Neue "
      + "Episoden werden abgelehnt, bis dieser Schalter eingeschaltet ist.",
  },
  capture_platform_turns: {
    label: "Plattform-Turns erfassen",
    explanation: "Am Ende jedes Plattform-Turns wird die Episode der Sitzung automatisch angelegt oder aktualisiert (setzt "
      + "„Sitzungsepisoden annehmen“ voraus).",
  },
};

// A switch without a German entry keeps the wording of the policy table.
export function switchCopy(locale: Locale, row: EpisodePolicySwitch): { label: string; explanation: string } {
  const german = GERMAN_SWITCHES[row.key] ?? row;
  return { label: text(locale, row.label, german.label), explanation: text(locale, row.explanation, german.explanation) };
}

export function episodeCopy(locale: Locale) {
  const t = (english: string, german: string) => text(locale, english, german);
  return {
    loading: t("Loading…", "Wird geladen…"),
    noOrigin: t("Episodes are refused until a platform operator sets the platform's public address, because they cannot "
      + "link back to their session without it.",
    "Episoden werden abgelehnt, bis der Plattformbetrieb die öffentliche Adresse der Plattform festlegt, denn ohne sie "
      + "können sie nicht auf ihre Sitzung verweisen."),
    title: t("Session episodes", "Sitzungsepisoden"),
    empty: t("The server returned no episode switches.", "Der Server hat keine Schalter für Episoden geliefert."),
    rights: t("Only a workspace admin or owner can change these switches.", "Nur Admins oder Owner des Workspace können diese Schalter ändern."),
    saved: (label: string, on: boolean) => t(`Saved: ${label} is ${on ? "on" : "off"}.`, `Gespeichert: ${label} ist ${on ? "ein" : "aus"}.`),
    other: t("Other policy keys (read-only)", "Weitere Richtlinienschlüssel (nur lesen)"),
    key: t("Key", "Schlüssel"),
    value: t("Value", "Wert"),
    notSet: t("not set", "nicht gesetzt"),
    kept: t("Saving a switch keeps these values unchanged.", "Beim Speichern eines Schalters bleiben diese Werte unverändert."),
  };
}
