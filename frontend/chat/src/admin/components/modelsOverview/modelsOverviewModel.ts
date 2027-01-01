// Global › Models: every provider set up the same way (LiteLLM from the company gateway is a
// provider like Bedrock), the models a workspace can choose with their price, and what the workspaces made of each:
// the global level defines, a workspace only narrows. Data: GET /api/v1/admin/model-catalog/overview.

import { text, type Locale } from "../../../i18n/index";
import { readJson } from "../../../features/format/adminPanelHelpers";
import type { StatusTone } from "../../../layout/StatusLabel";

export type OverviewProvider = {
  id: string;
  name: string;
  driver: string;
  endpoint: string | null;
  state: "connected" | "failing" | "off";
  error: string | null;
  models_found: number;
  models_on: number;
  loaded_at: string | null;
};

export type OverviewModel = {
  key: string;
  label: string;
  provider: string;
  price_in: number | null;
  price_out: number | null;
  cost_source: string | null;
  available_in: number;
  off_in: string[];
  default_in: string[];
  platform_default: boolean;
  provider_off?: boolean;
};

export type ModelsOverview = {
  providers: OverviewProvider[];
  models: OverviewModel[];
  workspaces: number;
  platform_default: string | null;
};

export const OVERVIEW_PATH = "/api/v1/admin/model-catalog/overview";
export const loadModelsOverview = (): Promise<ModelsOverview> => readJson<ModelsOverview>(OVERVIEW_PATH);

const STATE: Record<OverviewProvider["state"], { label: string; tone: StatusTone }> = {
  connected: { label: "Connected", tone: "success" },
  failing: { label: "Not reachable", tone: "problem" },
  off: { label: "Switched off", tone: "neutral" },
};

const STATE_DE: Record<OverviewProvider["state"], string> = {
  connected: "Verbunden", failing: "Nicht erreichbar", off: "Ausgeschaltet",
};

export function providerState(provider: OverviewProvider, locale: Locale = "en"): { label: string; tone: StatusTone } {
  const key = STATE[provider.state] ? provider.state : "connected";
  return { ...STATE[key], label: text(locale, STATE[key].label, STATE_DE[key]) };
}

/** "14 models found · 6 switched on"; an off provider says what that means instead. */
export function providerModelsLine(provider: OverviewProvider, locale: Locale = "en"): string {
  const { models_found: found, models_on: on } = provider;
  if (provider.state === "off") {
    return text(locale, "Its models are not offered and not used as fallback.",
      "Die Modelle werden weder angeboten noch als Ausweichmodell verwendet.");
  }
  if (!found) return text(locale, "No models loaded yet.", "Noch keine Modelle geladen.");
  return text(locale, `${found} model${found === 1 ? "" : "s"} found · ${on} switched on`,
    `${found} ${found === 1 ? "Modell" : "Modelle"} gefunden · ${on} eingeschaltet`);
}

/** "$0.14 / $0.40" per 1M tokens, or null when the price is missing (the row then offers to set it). */
export function priceText(model: OverviewModel): string | null {
  if (model.price_in == null || model.price_out == null) return null;
  const usd = (value: number) => `$${value.toFixed(2)}`;
  return `${usd(model.price_in)} / ${usd(model.price_out)}`;
}

/** "All 5", "Selected: 2", "None". */
export function availableText(model: OverviewModel, workspaces: number, locale: Locale = "en"): string {
  if (model.provider_off) return text(locale, "Not offered: provider switched off", "Nicht angeboten: Anbieter ausgeschaltet");
  if (!workspaces) return "–";
  if (model.available_in >= workspaces) return `${text(locale, "All", "Alle")} ${workspaces}`;
  if (!model.available_in) return text(locale, "None", "Keine");
  return `${text(locale, "Selected", "Ausgewählt")}: ${model.available_in}`;
}

const quoted = (name: string, locale: Locale) => text(locale, `“${name}”`, `„${name}“`);
const workspaceCount = (count: number, locale: Locale) => `${count} ${text(locale, "workspaces", "Arbeitsbereichen")}`;

function names(list: string[], locale: Locale): string {
  return list.length <= 2 ? list.map((name) => quoted(name, locale)).join(", ") : workspaceCount(list.length, locale);
}

/** What the workspaces changed: where it is their default, where they switched it off. */
export function workspaceChanges(model: OverviewModel, locale: Locale = "en"): string {
  const parts: string[] = [];
  if (model.default_in.length) parts.push(`${text(locale, "Default in", "Standard in")} ${names(model.default_in, locale)}`);
  if (model.off_in.length) {
    const where = model.off_in.length === 1 ? quoted(model.off_in[0], locale) : workspaceCount(model.off_in.length, locale);
    parts.push(`${text(locale, "Off in", "Aus in")} ${where}`);
  }
  return parts.join(" · ") || text(locale, "none", "keine");
}
