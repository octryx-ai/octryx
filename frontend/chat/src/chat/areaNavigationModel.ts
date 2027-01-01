import type { WorkspaceArea } from "../features/workspace/workspaceAreas";
import { text, type Locale } from "../i18n/index";
import { isDestinationActive, type WorkspaceDestination } from "./workspaceDestinations";

const PINNED_AREAS: ReadonlySet<WorkspaceArea> = new Set<WorkspaceArea>(["chat", "knowledge", "work", "coding"]);

export function currentDestination(destinations: WorkspaceDestination[], activeArea: WorkspaceArea) {
  return destinations.find((item) => isDestinationActive(item, activeArea));
}

/** The header's own buttons: the pinned areas, then the open area when it is not one of them. */
export function headerDestinations(destinations: WorkspaceDestination[], activeArea: WorkspaceArea): WorkspaceDestination[] {
  return destinations.filter((item) => PINNED_AREAS.has(item.area) || isDestinationActive(item, activeArea));
}

export function setupTooltip(locale: Locale, progress: string | null, workspace?: string): string {
  const count = /(\d+) of (\d+)/.exec(progress ?? "");
  const german = count ? `Einrichtung: ${count[1]} von ${count[2]} erledigt` : progress;
  return text(locale,
    `${progress}${workspace ? ` for ${workspace}` : ""} · Open the setup guide`,
    `${german}${workspace ? ` für ${workspace}` : ""} · Einrichtungsanleitung öffnen`);
}

// Admin pages in the compact menu, by "admin:<key>"; Work, Coding and Agents pages bring their own German name (`de`).
const GERMAN_PAGE_LABELS: Readonly<Record<string, string>> = {
  "admin:problems": "Probleme",
  "admin:workspaces": "Arbeitsbereiche",
  "admin:connections": "Verbindungen",
  "admin:models": "Modelle",
  "admin:rules": "Regeln",
  "admin:people": "Personen & Anmeldung",
  "admin:platform": "Plattform",
};

/** `de` is the page's own German name; without it the list above names the page. */
export type AreaPage = { id: string; label: string; de?: string; testId: string; open: () => void };

const germanLabel = (page: AreaPage) => page.de ?? GERMAN_PAGE_LABELS[page.id];

export function pageLabel(locale: Locale, page: AreaPage): string {
  return text(locale, page.label, germanLabel(page) ?? page.label);
}

const normalized = (value: string) => value.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

export function pageMatches(page: AreaPage, query: string): boolean {
  const names = normalized(`${page.label}\n${germanLabel(page) ?? ""}`);
  return normalized(query).split(/\s+/).filter(Boolean).every((word) => names.includes(word));
}
