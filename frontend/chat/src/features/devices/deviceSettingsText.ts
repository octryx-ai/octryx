// German for the "Workflow runs on devices" and "Tool defaults" cards, keyed by the English text the models and cards
// own. State keeps the English sentence, so an open message follows the language. Phase and tool names stay as they are.
import { text, useLocale, type Locale } from "../../i18n/index";
import { MAX_BROWSER_PHASES, MAX_BROWSER_PHASE_CHARS, MAX_PR_SIZE_LIMIT, MIN_SOURCES_HIGH, MIN_SOURCES_LOW } from "./runPhaseSettingsModel";
import { HARD_RULES_LINE, MAX_ALLOWED_TOOLS, MAX_TOOL_NAME_CHARS } from "./toolDefaultsModel";

const RUN_PHASES: Record<string, string> = {
  "The run settings could not be loaded.": "Die Laufeinstellungen konnten nicht geladen werden.",
  "Browser in phases": "Browser in Phasen",
  "Research phases": "Recherchephasen",
  "Minimum sources": "Mindestanzahl Quellen",
  "Attempts after failed checks": "Versuche nach fehlgeschlagenen Prüfungen",
  "Pull request size limit (changed lines)": "Grössenlimit für Pull Requests (geänderte Zeilen)",
  "No phase: only phases whose workflow asks for a browser get one.":
    "Keine Phase: Nur Phasen, deren Workflow einen Browser verlangt, erhalten einen.",
  "No phase: no phase has to research on the web.": "Keine Phase: Keine Phase muss im Web recherchieren.",
  "Saved. Research phases of runs started from now on need this many sources.":
    "Gespeichert. Recherchephasen ab jetzt gestarteter Läufe brauchen so viele Quellen.",
  "Saved. Runs use this from their next failed check.": "Gespeichert. Läufe verwenden dies ab ihrer nächsten fehlgeschlagenen Prüfung.",
  "Saved. Runs started from now on use this limit.": "Gespeichert. Ab jetzt gestartete Läufe verwenden dieses Limit.",
  [`A phase has at most ${MAX_BROWSER_PHASE_CHARS} characters.`]: `Eine Phase hat höchstens ${MAX_BROWSER_PHASE_CHARS} Zeichen.`,
  "This phase is already listed.": "Diese Phase ist bereits aufgeführt.",
  [`At most ${MAX_BROWSER_PHASES} phases.`]: `Höchstens ${MAX_BROWSER_PHASES} Phasen.`,
  [`Enter a whole number from 0 to ${MAX_PR_SIZE_LIMIT}, or leave it empty for the workflow's limit.`]:
    `Geben Sie eine ganze Zahl von 0 bis ${MAX_PR_SIZE_LIMIT} ein, oder lassen Sie das Feld für das Limit des Workflows leer.`,
  [`Enter a whole number from ${MIN_SOURCES_LOW} to ${MIN_SOURCES_HIGH}.`]:
    `Geben Sie eine ganze Zahl von ${MIN_SOURCES_LOW} bis ${MIN_SOURCES_HIGH} ein.`,
  [`Each phase is <workflow>.<phase> with up to ${MAX_BROWSER_PHASE_CHARS} characters; at most ${MAX_BROWSER_PHASES} phases.`]:
    `Jede Phase hat die Form <workflow>.<phase> mit bis zu ${MAX_BROWSER_PHASE_CHARS} Zeichen; höchstens ${MAX_BROWSER_PHASES} Phasen.`,
  [`Each research phase is <workflow>.<phase> with up to ${MAX_BROWSER_PHASE_CHARS} characters; at most ${MAX_BROWSER_PHASES} phases.`]:
    `Jede Recherchephase hat die Form <workflow>.<phase> mit bis zu ${MAX_BROWSER_PHASE_CHARS} Zeichen; höchstens ${MAX_BROWSER_PHASES} Phasen.`,
  "The server did not accept this setting; reload the page and try again.":
    "Der Server hat diese Einstellung nicht angenommen; laden Sie die Seite neu und versuchen Sie es erneut.",
  "The Workspace's coding-tool policy has an invalid value; fix it in this section first.":
    "Die Richtlinie für Coding-Werkzeuge des Workspace enthält einen ungültigen Wert; korrigieren Sie ihn zuerst in diesem Abschnitt.",
};

const TOOL_DEFAULTS: Record<string, string> = {
  "The tool defaults could not be loaded.": "Die Werkzeugstandards konnten nicht geladen werden.",
  "Tools without a rule": "Werkzeuge ohne Regel",
  "Deny: a tool no rule names is refused, except the tools listed below.":
    "Ablehnen: Ein Werkzeug, das keine Regel nennt, wird abgelehnt, ausser den unten aufgeführten.",
  "Allow and log": "Erlauben und protokollieren",
  Deny: "Ablehnen",
  "Web search and fetch": "Websuche und Webabruf",
  "Research phases only: other phases cannot search or fetch web pages. Off: no phase can.":
    "Nur Recherchephasen: Andere Phasen können keine Webseiten suchen oder abrufen. Aus: Keine Phase kann es.",
  "Every phase": "Jede Phase",
  "Research phases only": "Nur Recherchephasen",
  Off: "Aus",
  "Shell commands": "Shell-Befehle",
  "Strict: only test commands and the read commands an admin allowed run in the shell.":
    "Streng: In der Shell laufen nur Testbefehle und die von einem Admin erlaubten Lesebefehle.",
  Free: "Frei",
  Strict: "Streng",
  "Edits outside a phase's paths": "Änderungen ausserhalb der Pfade einer Phase",
  "Strict: an edit outside the paths the phase names is refused instead of logged.":
    "Streng: Eine Änderung ausserhalb der von der Phase genannten Pfade wird abgelehnt statt protokolliert.",
  Refuse: "Ablehnen",
  "Model not in the list": "Modell nicht in der Liste",
  "Nearest listed model: a device turn asking for a model outside the Workspace's list runs on the closest listed one instead of being refused.":
    "Nächstes gelistetes Modell: Verlangt ein Geräteschritt ein Modell ausserhalb der Workspace-Liste, läuft er auf dem ähnlichsten gelisteten Modell, statt abgelehnt zu werden.",
  "List only": "Nur Liste",
  "Nearest listed model": "Nächstes gelistetes Modell",
  "Sandbox network": "Sandbox-Netzwerk",
  "Allowlist: the sandbox reaches only the domains under Claude Code sandbox network on this page.":
    "Erlaubnisliste: Die Sandbox erreicht nur die Domains unter „Claude Code sandbox network“ auf dieser Seite.",
  Open: "Offen",
  "Allowlist only": "Nur Erlaubnisliste",
  "Browser pages": "Browserseiten",
  "Local only: a run's browser opens only localhost of your own app, no external pages.":
    "Nur lokal: Der Browser eines Laufs öffnet nur localhost der eigenen App, keine externen Seiten.",
  "External pages too": "Auch externe Seiten",
  "Local only": "Nur lokal",
  [HARD_RULES_LINE]: "Keine Einstellungen, immer durchgesetzt: Lesen von Zugangsdaten, Uploads, Löschen ausserhalb des Auftragsordners, "
    + "zerstörerische Befehlsmuster und Pushes durch die Plattform.",
  "Enter a tool name, for example web.run or mcp__server__tool.":
    "Geben Sie einen Werkzeugnamen ein, zum Beispiel web.run oder mcp__server__tool.",
  [`A tool name has at most ${MAX_TOOL_NAME_CHARS} characters.`]: `Ein Werkzeugname hat höchstens ${MAX_TOOL_NAME_CHARS} Zeichen.`,
  "This tool is already listed.": "Dieses Werkzeug ist bereits aufgeführt.",
  [`At most ${MAX_ALLOWED_TOOLS} tools; remove one first.`]: `Höchstens ${MAX_ALLOWED_TOOLS} Werkzeuge; entfernen Sie zuerst eines.`,
  "The server did not accept these tool defaults; reload the page and try again.":
    "Der Server hat diese Werkzeugstandards nicht angenommen; laden Sie die Seite neu und versuchen Sie es erneut.",
  "The server does not know this value; reload the page and try again.":
    "Der Server kennt diesen Wert nicht; laden Sie die Seite neu und versuchen Sie es erneut.",
  [`Each tool name has 1 to ${MAX_TOOL_NAME_CHARS} characters; at most ${MAX_ALLOWED_TOOLS} tools.`]:
    `Jeder Werkzeugname hat 1 bis ${MAX_TOOL_NAME_CHARS} Zeichen; höchstens ${MAX_ALLOWED_TOOLS} Werkzeuge.`,
  "The Workspace's coding-tool policy has an invalid value; fix it on this page first.":
    "Die Richtlinie für Coding-Werkzeuge des Workspace enthält einen ungültigen Wert; korrigieren Sie ihn zuerst auf dieser Seite.",
};

const GERMAN: Record<string, string> = {
  ...RUN_PHASES,
  ...TOOL_DEFAULTS,
  "Only the Workspace's admins and owners change these settings.": "Nur Admins und Eigentümer des Workspace ändern diese Einstellungen.",
  "Only the Workspace's admins and owners change this.": "Nur Admins und Eigentümer des Workspace ändern dies.",
  "This Workspace no longer exists or you are no longer a member.":
    "Dieser Workspace existiert nicht mehr, oder Sie sind dort nicht mehr Mitglied.",
  "The change could not be saved. Try again.": "Die Änderung konnte nicht gespeichert werden. Versuchen Sie es erneut.",
};

const PATTERNS: Array<[RegExp, (example: string) => string]> = [
  [/^Enter a phase, for example (.+)\.$/, (example) => `Geben Sie eine Phase ein, zum Beispiel ${example}.`],
  [/^Write it as <workflow>\.<phase>, for example (.+) \(letters, digits, - and _\)\.$/,
    (example) => `Schreiben Sie sie als <workflow>.<phase>, zum Beispiel ${example} (Buchstaben, Ziffern, - und _).`],
];

/** A fixed sentence of the two cards in the shown language; a text without a German version stays as it is. */
export function deviceSettingsText(locale: Locale, english: string): string {
  if (locale !== "de") return english;
  if (GERMAN[english]) return GERMAN[english];
  for (const [pattern, german] of PATTERNS) {
    const match = pattern.exec(english);
    if (match) return german(match[1]);
  }
  return english;
}

/** `t` takes both languages; `say` looks up a sentence the models or cards own. */
export function useDeviceSettingsText() {
  const locale = useLocale();
  return {
    locale,
    t: (english: string, german: string) => text(locale, english, german),
    say: (english: string) => deviceSettingsText(locale, english),
  };
}
