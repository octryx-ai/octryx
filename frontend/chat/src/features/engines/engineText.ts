// The words of the personal coding engine choice in both languages, and the texts all engine cards share. Engine
// names stay as they are.
import { text, type Locale } from "../../i18n/index";
import {
  ENGLISH_REFUSALS, allowedProblem, effectiveLine, engineLabel, engineSaveErrors, notAllowedNotice, platformDefaultHint,
  type EffectiveEngine, type EngineErrors, type EngineOption, type EngineRefusalWords, type EngineScope, type EngineSource,
} from "./engineModel";

export type EngineLoadProblem = "unreadable" | "unavailable";

export function engineLoadProblemText(problem: EngineLoadProblem, locale: Locale = "en"): string {
  return problem === "unreadable"
    ? text(locale, "The server's answer was not an engine setting.", "Die Antwort des Servers war keine Engine-Einstellung.")
    : text(locale, "The coding engine setting could not be loaded.", "Die Einstellung der Coding-Engine konnte nicht geladen werden.");
}

export function engineDescription(engine: string, locale: Locale = "en"): string {
  if (engine === "claude_code") return text(locale, "Anthropic's coding agent.", "Der Coding-Agent von Anthropic.");
  if (engine === "codex") {
    return text(locale, "OpenAI's coding agent, on the Workspace's company models through the gateway.",
      "Der Coding-Agent von OpenAI, auf den Firmenmodellen des Arbeitsbereichs über das Gateway.");
  }
  return "";
}

const GERMAN_SOURCES: Record<EngineSource, string> = {
  person: "Ihre Auswahl",
  workspace: "Standard des Arbeitsbereichs",
  platform: "Plattformstandard",
};

export function effectiveText(locale: Locale, effective: EffectiveEngine): string {
  return text(locale, effectiveLine(effective),
    `Sie verwenden: ${engineLabel(effective.engine)} (${GERMAN_SOURCES[effective.source]})`);
}

export function notAllowedText(locale: Locale, effective: EffectiveEngine): string | null {
  const english = notAllowedNotice(effective);
  return english && text(locale, english,
    `Ihre Auswahl ${engineLabel(effective.personChoice)} ist in diesem Arbeitsbereich nicht erlaubt; es gilt der Standard des Arbeitsbereichs.`);
}

/** Title and description of one choice; the option without a value follows the Workspace. */
export function personalOptionText(locale: Locale, option: EngineOption, effective: EffectiveEngine): { title: string; desc: string } {
  if (!option.value) {
    return {
      title: text(locale, option.label, `Standard des Arbeitsbereichs (${engineLabel(effective.workspaceDefault)})`),
      desc: text(locale, "Follows the Workspace's setting.", "Folgt der Einstellung des Arbeitsbereichs."),
    };
  }
  return {
    title: option.label,
    desc: option.hint ? text(locale, option.hint, "In diesem Arbeitsbereich nicht erlaubt") : engineDescription(option.value, locale),
  };
}

const GERMAN_REFUSALS: EngineRefusalWords = {
  codes: {
    allowed_must_name_an_engine: "Erlauben Sie mindestens eine Engine.",
    duplicate_engine: "Jede Engine kann nur einmal erlaubt werden.",
    engine_unknown: "Wählen Sie Claude Code oder Codex.",
    default_not_allowed: "Der Standard muss eine der erlaubten Engines sein.",
    agent_gateway_policy_invalid: "Die Richtlinie für Coding-Werkzeuge dieses Arbeitsbereichs enthält einen ungültigen Wert; korrigieren Sie sie zuerst in den Einstellungen des Arbeitsbereichs.",
    engine_not_allowed_in_workspace: "Diese Engine ist in diesem Arbeitsbereich nicht erlaubt.",
  },
  forbidden: {
    platform: "Nur Plattform-Admins können den Plattformstandard ändern.",
    workspace: "Nur Admins und Eigentümer des Arbeitsbereichs können dies ändern.",
    person: "Sie dürfen diese Einstellung nicht ändern.",
  },
  refusedValue: "Dieser Wert wurde abgelehnt.",
  notFound: "Dieser Arbeitsbereich wurde nicht gefunden, oder Sie sind dort nicht Mitglied.",
  failed: "Die Anfrage ist fehlgeschlagen.",
  notSaved: "Nicht gespeichert",
};

/** The Workspace default's choices: the one without a value follows the platform. */
export function defaultOptionText(locale: Locale, option: EngineOption, platformDefault: string): string {
  return option.value ? option.label : text(locale, option.label, `Plattformstandard (${engineLabel(platformDefault)})`);
}

export function platformHintText(locale: Locale, allowed: string[], platformDefault: string, engines: readonly string[]): string | null {
  const english = platformDefaultHint(allowed, platformDefault, engines);
  const first = engines.find((engine) => allowed.includes(engine)) ?? allowed[0];
  return english && text(locale, english,
    `${engineLabel(platformDefault)} ist hier nicht erlaubt, daher bedeutet „Plattformstandard“ ${engineLabel(first)}.`);
}

export function allowedProblemText(locale: Locale, allowed: string[]): string | null {
  const english = allowedProblem(allowed);
  return english && text(locale, english, GERMAN_REFUSALS.codes.allowed_must_name_an_engine);
}

/** Why a choice was not saved, kept as a value so an open message follows the language. */
export type EngineSaveFailure = { kind: "refused"; status: number; body: unknown } | { kind: "unreadable" } | { kind: "unreachable" };

export const personalSaveErrors = (locale: Locale, failure: EngineSaveFailure): EngineErrors => engineFailureErrors(locale, failure, "person");

export function engineFailureErrors(locale: Locale, failure: EngineSaveFailure, scope: EngineScope): EngineErrors {
  if (failure.kind === "refused") {
    return engineSaveErrors(failure.status, failure.body, scope, locale === "de" ? GERMAN_REFUSALS : ENGLISH_REFUSALS);
  }
  return { general: failure.kind === "unreadable"
    ? text(locale, "Not saved: the server's answer was not an engine setting.",
      "Nicht gespeichert: Die Antwort des Servers war keine Engine-Einstellung.")
    : text(locale, "Not saved: the request did not reach the server.",
      "Nicht gespeichert: Die Anfrage hat den Server nicht erreicht.") };
}
