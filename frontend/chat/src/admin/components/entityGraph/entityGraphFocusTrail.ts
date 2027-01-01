import { text, type Locale } from "../../../i18n/index";
import type { GraphLayer } from "./entityGraphTypes";

export type GraphContext = {
  layers?: GraphLayer[];
  query: string;
  focusNodeId: string;
  focusName: string;
  selectedId: string;
};

export const START_CONTEXT: GraphContext = { query: "", focusNodeId: "", focusName: "", selectedId: "" };

export function pushContext(trail: GraphContext[], current: GraphContext): GraphContext[] {
  return [...trail, current];
}

export function popContext(trail: GraphContext[]): { previous: GraphContext; trail: GraphContext[] } | null {
  if (!trail.length) return null;
  return { previous: trail[trail.length - 1], trail: trail.slice(0, -1) };
}

export function contextLabel(context: GraphContext, locale: Locale = "en"): string {
  if (context.focusNodeId) {
    return text(locale, `relationships around ${context.focusName || "the previous entity"}`,
      `den Beziehungen um ${context.focusName || "die vorherige Entität"}`);
  }
  if (context.query) return text(locale, `results for “${context.query}”`, `den Ergebnissen für „${context.query}“`);
  return text(locale, "the full view", "der Gesamtansicht");
}

export function focusHeading(context: GraphContext, locale: Locale = "en"): string | null {
  if (!context.focusNodeId) return null;
  return text(locale, `Relationships around ${context.focusName || "the selected entity"}`,
    `Beziehungen um ${context.focusName || "die ausgewählte Entität"}`);
}

export function crumbLabel(context: GraphContext, locale: Locale = "en"): string {
  if (context.focusNodeId) return context.focusName || text(locale, "Selected entity", "Ausgewählte Entität");
  if (context.query) return text(locale, `“${context.query}”`, `„${context.query}“`);
  return text(locale, "All entities", "Alle Entitäten");
}

export function cutTrail(trail: GraphContext[], index: number): { previous: GraphContext; trail: GraphContext[] } | null {
  if (index < 0 || index >= trail.length) return null;
  return { previous: trail[index], trail: trail.slice(0, index) };
}
