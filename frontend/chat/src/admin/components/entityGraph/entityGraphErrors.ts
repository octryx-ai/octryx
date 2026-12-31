import { text, type Locale } from "../../../i18n/index";

// State keeps the English message; the view selects the language, so a shown error follows a language change.
export const GRAPH_ERRORS = {
  workspace: "The graph response does not match this workspace.",
  load: "Failed to load graph",
  timeout: "The graph did not load within 90 seconds. Try again.",
  details: "Node details are currently unavailable.",
  detailsLoad: "Could not load node details.",
  expand: "Could not expand this entity.",
  chooseWorkspace: "Choose a workspace to explore its graph.",
} as const;

const GERMAN: Record<string, string> = {
  [GRAPH_ERRORS.workspace]: "Die Antwort des Graphen passt nicht zu diesem Workspace.",
  [GRAPH_ERRORS.load]: "Der Graph konnte nicht geladen werden.",
  [GRAPH_ERRORS.timeout]: "Der Graph wurde nicht innerhalb von 90 Sekunden geladen. Versuchen Sie es erneut.",
  [GRAPH_ERRORS.details]: "Die Details zu dieser Entität sind derzeit nicht verfügbar.",
  [GRAPH_ERRORS.detailsLoad]: "Die Details zu dieser Entität konnten nicht geladen werden.",
  [GRAPH_ERRORS.expand]: "Diese Entität konnte nicht erweitert werden.",
  [GRAPH_ERRORS.chooseWorkspace]: "Wählen Sie einen Workspace, um seinen Graphen zu erkunden.",
};

/** The graph's own messages in the chosen language; a message from the server is shown as it came. */
export function graphErrorText(locale: Locale, message: string): string {
  return text(locale, message, Object.hasOwn(GERMAN, message) ? GERMAN[message] : message);
}
