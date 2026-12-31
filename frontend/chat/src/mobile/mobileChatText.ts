// Words of the phone's Home, Chats, chat and new chat pages that are built from values. English comes from the models
// that own it; names, model labels and server texts stay as they are.

import { ROUTE_GOVERNED, ROUTE_SEAT } from "../features/engines/engineRoutes";
import { text, type Locale } from "../i18n/index";
import { runLine, runLineText, type RunLine } from "./engineSeatModel";
import type { DeviceThread } from "./mobileDeviceChats";
import { contextLabel, shortTime, usageText, type ContextUsage, type Usage } from "./mobileUsageModel";
import { workspaceName, type WorkspaceRef } from "./mobileWorkspace";
import { approvalMeta } from "./phoneApprovals";

type Choice = { id: string; label: string };

const EFFORT_DE: Record<string, string> = {
  "": "Aufwand",
  low: "Geringer Aufwand",
  medium: "Mittlerer Aufwand",
  high: "Hoher Aufwand",
  xhigh: "Sehr hoher Aufwand",
  max: "Maximaler Aufwand",
};
const MODE_DE: Record<string, string> = {
  "": "Erst fragen",
  acceptEdits: "Änderungen annehmen",
  plan: "Nur planen",
  bypassPermissions: "Bypass (ohne Rückfragen)",
};
const THINKING_DE: Record<string, string> = {
  off: "Ohne Nachdenken",
  light: "Kurz nachdenken",
  deep: "Gründlich nachdenken",
};
const ROUTE_DE: Record<string, string> = { [ROUTE_SEAT]: "Eigenes Abo", [ROUTE_GOVERNED]: "Firmenmodell" };
const UNIT_DE: Record<string, string> = { min: "Min.", h: "Std.", d: "Tg." };

const choiceText = (locale: Locale, choice: Choice, german: Record<string, string>) =>
  text(locale, choice.label, german[choice.id] ?? choice.label);

export const effortText = (locale: Locale, choice: Choice) => choiceText(locale, choice, EFFORT_DE);
export const modeText = (locale: Locale, choice: Choice) => choiceText(locale, choice, MODE_DE);
export const thinkingText = (locale: Locale, choice: Choice) => choiceText(locale, choice, THINKING_DE);
export const defaultModelText = (locale: Locale) => text(locale, "Default model", "Standardmodell");

/** The payment route of a run ("Own subscription", "Company model"). */
export const routeText = (locale: Locale, route: string) => text(locale, route, ROUTE_DE[route] ?? route);

export function localRunLine(locale: Locale, line: RunLine): RunLine {
  return line.route ? { ...line, route: routeText(locale, line.route) } : line;
}

/** Where a chat runs: its engine, route, model and Mac, or the Server. */
export function threadPlaceText(locale: Locale, target: DeviceThread["executionTarget"]): string {
  if (target?.kind !== "device") return "Server";
  if (!target.engine && !target.profile && !target.model) return target.deviceName || "Mac";
  return runLineText(localRunLine(locale, runLine(target)), target.deviceName);
}

export function relativeTime(locale: Locale, iso: string | null | undefined): string {
  const value = shortTime(iso);
  if (locale === "en" || !value) return value;
  const [amount, unit] = value.split(" ");
  return unit ? `${amount} ${UNIT_DE[unit] ?? unit}` : "jetzt";
}

export function usageLineText(locale: Locale, usage: Usage): string {
  if (locale === "en") return usageText(usage);
  const { seat, budget } = usage;
  return [
    seat && `Abo ${seat.percent} % (${seat.window})`,
    budget && `API ${budget.spent.toFixed(0)} von ${budget.limit.toFixed(0)} $ heute`,
  ]
    .filter(Boolean)
    .join(" · ");
}

export function approvalLineText(
  locale: Locale,
  { workspace, requestedBy, createdAt }: { workspace: string; requestedBy: string; createdAt: string | null },
): string {
  if (locale === "en")
    return ["Approval", approvalMeta({ workspace, requestedBy, ago: shortTime(createdAt) })].filter(Boolean).join(" · ");
  const ago = relativeTime(locale, createdAt);
  const when = ago === "jetzt" ? "gerade eben" : ago && `vor ${ago}`;
  return ["Freigabe", workspace, requestedBy, when].filter(Boolean).join(" · ");
}

export function contextText(locale: Locale, context: ContextUsage, compacted: { count: number; freed: number }): string {
  const label = contextLabel(context);
  const fill = text(locale, label, label.replace(/^Context/, "Kontext"));
  if (!compacted.count) return fill;
  return `${fill} · ${text(locale, "compacted", "verdichtet")} ${compacted.count}× (−${Math.round(compacted.freed / 1000)}k)`;
}

export const allWorkspacesText = (locale: Locale) => text(locale, "All workspaces", "Alle Arbeitsbereiche");

export function workspaceTitle(locale: Locale, workspace: string, workspaces: WorkspaceRef[]): string {
  const known = workspaces.some((item) => item.id === workspace);
  return known ? workspaceName(workspace, workspaces) : allWorkspacesText(locale);
}
