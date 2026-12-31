// Counts sources, not documents or indexing jobs: the sources are what Knowledge learns from.

import { text, type Locale } from "../../i18n/index";
import type { SourceListing } from "../workspaceKnowledge/workspaceKnowledgeTypes";
import type { SourceConnector } from "../workspaceKnowledge/connectorTypes";
import { instanceSchedulerState } from "../workspaceKnowledge/connectorFreshness";
import { sourceState } from "../workspaceKnowledge/sources/sourceState";
import type { SourceStateWord } from "../workspaceKnowledge/sources/sourceState";
import { hasNoDocuments, indexingJobs, plural } from "./knowledgeEntryModel";

export type ConnectorListing = { connectors: SourceConnector[]; instance_scheduler_enabled?: boolean };

export type StatusInput = {
  listing: SourceListing | null;
  sourcesFailed: boolean;
  connectors: ConnectorListing | null;
  connectorsFailed: boolean;
};

export type StatusTone = "plain" | "muted" | "attention";
export type StatusItem = { key: "sources" | "state"; label: string; text: string; tone: StatusTone };

export function sourcesStatus(input: StatusInput, locale: Locale = "en"): StatusItem {
  const item = { key: "sources" as const, label: text(locale, "Sources", "Quellen") };
  if (input.connectorsFailed) return { ...item, text: text(locale, "Sources unavailable", "Quellen nicht verfügbar"), tone: "attention" };
  if (!input.connectors) return { ...item, text: text(locale, "Loading sources…", "Quellen werden geladen…"), tone: "muted" };
  const count = input.connectors.connectors.length;
  if (count) return { ...item, text: text(locale, plural(count, "source", "sources"), plural(count, "Quelle", "Quellen")), tone: "plain" };
  const uploads = input.listing && !hasNoDocuments(input.listing);
  return { ...item, text: uploads ? text(locale, "No connected sources", "Keine verbundenen Quellen") : text(locale, "No sources yet", "Noch keine Quellen"), tone: "plain" };
}

export function freshnessStatus(input: StatusInput, now = Date.now(), locale: Locale = "en"): StatusItem | null {
  const settled = (input.listing || input.sourcesFailed) && (input.connectors || input.connectorsFailed);
  if (!settled) return null;
  const item = { key: "state" as const, label: text(locale, "State", "Status") };
  const connectors = input.connectors?.connectors ?? [];
  const schedulingOn = instanceSchedulerState(input.connectors) !== "off";
  const words = connectors.map((connector) => sourceState(connector, false, schedulingOn, now).word);
  const count = (word: SourceStateWord) => words.filter((entry) => entry === word).length;
  const jobs = input.listing && !input.sourcesFailed ? indexingJobs(input.listing) : null;
  const attention = count("Needs attention");
  if (attention) return { ...item, text: text(locale, `${attention} ${attention === 1 ? "needs" : "need"} attention`, `${attention} mit Handlungsbedarf`), tone: "attention" };
  if (jobs?.failed) return { ...item, text: text(locale, `Indexing: ${jobs.failed} failed`, `Indexierung · ${jobs.failed} fehlgeschlagen`), tone: "attention" };
  const stale = count("Out of date");
  if (stale) return { ...item, text: text(locale, `${stale} out of date`, `${stale} veraltet`), tone: "attention" };
  if (jobs?.waiting) return { ...item, text: text(locale, `Indexing: ${jobs.waiting} waiting`, `Indexierung · ${jobs.waiting} ausstehend`), tone: "muted" };
  if (count("Syncing")) return { ...item, text: text(locale, "syncing", "Synchronisierung läuft"), tone: "muted" };
  const never = count("Never synced");
  if (never) return { ...item, text: text(locale, `${never} never synced`, `${never} noch nie synchronisiert`), tone: "muted" };
  if (!words.length) return null;
  if (words.every((word) => word === "Paused")) return { ...item, text: text(locale, "paused", "pausiert"), tone: "muted" };
  // "Up to date" only while schedules keep every source current, as on the Sources page.
  return { ...item, text: count("Synced") ? text(locale, "synced", "synchronisiert") : text(locale, "up to date", "aktuell"), tone: "plain" };
}

export function statusItems(input: StatusInput, now = Date.now(), locale: Locale = "en"): StatusItem[] {
  const state = freshnessStatus(input, now, locale);
  return [sourcesStatus(input, locale), ...(state ? [state] : [])];
}
