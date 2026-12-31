// The words of the problem alert settings in both languages; Slack and Microsoft Teams are names and stay.
import { text, type Locale } from "../../i18n/index";
import {
  PROBLEM_EVENT_LABEL, TEST_SENT, channelInfo, type AlertChannel, type AlertChannelInfo, type workspaceAlertState,
} from "./problemAlertsModel";

/** A failed request: the server's own message, shown as sent, or null when it gave none. */
export type AlertProblem = { detail: string | null };

export const alertProblem = (error: unknown): AlertProblem =>
  ({ detail: (error instanceof Error && error.message) || null });

export function alertProblemText(locale: Locale, problem: AlertProblem): string {
  return problem.detail ?? text(locale, "That did not work. Try again.", "Das hat nicht funktioniert. Versuchen Sie es erneut.");
}

export function problemEventText(locale: Locale): string {
  return text(locale, PROBLEM_EVENT_LABEL, "Probleme mit Läufen und Geräten");
}

export function testSentText(locale: Locale): string {
  return text(locale, TEST_SENT, "Test gesendet; er wird zugestellt.");
}

export function alertChannelText(locale: Locale, info: AlertChannelInfo): string {
  return info.key === "email" ? text(locale, info.label, "E-Mail") : info.label;
}

/** A subscription's channel by its wire key; an unknown key stays as sent. */
export function channelTypeText(locale: Locale, channelType: string): string {
  const info = channelInfo(channelType);
  return info ? alertChannelText(locale, info) : channelType;
}

type WorkspaceAlertState = ReturnType<typeof workspaceAlertState>;

const GERMAN_STATES: Record<WorkspaceAlertState, string> = {
  Active: "Aktiv",
  Off: "Aus",
  "Needs configuration": "Konfiguration erforderlich",
};

export function alertStateText(locale: Locale, state: WorkspaceAlertState): string {
  return text(locale, state, GERMAN_STATES[state]);
}

/** The alerts of one channel, as the name of a switch, a menu and a panel. */
export function channelAlertsText(locale: Locale, info: AlertChannelInfo): string {
  const channel = alertChannelText(locale, info);
  return text(locale, `${channel} alerts`, `Benachrichtigungen per ${channel}`);
}

const GERMAN_TARGETS: Record<AlertChannel, string> = {
  email: "E-Mail-Adresse",
  slack: "Slack-Kanal oder Mitglieds-ID",
  teams: "Teams-Ziel",
};

export function alertTargetText(locale: Locale, info: AlertChannelInfo): string {
  return text(locale, info.targetLabel, GERMAN_TARGETS[info.key]);
}
