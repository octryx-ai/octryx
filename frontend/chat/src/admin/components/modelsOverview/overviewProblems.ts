import { text, type Locale } from "../../../i18n/index";
import type { AdminTab } from "../../../features/governance/adminPanelTypes.governance";
import { priceText, type ModelsOverview, type OverviewModel, type OverviewProvider } from "./modelsOverviewModel";
import type { OverviewFilters } from "./overviewReturn";

export type OverviewProblem = {
  id: string; title: string; detail: string; fix: string; tab: AdminTab; section: string; rowKey: string;
};

const PRICED_ELSEWHERE = new Set(["governed_free", "gateway_reported"]);

/** Usage of this model cannot be costed: no price, and no contract that states one. */
export const missingPrice = (model: OverviewModel): boolean =>
  priceText(model) === null && !PRICED_ELSEWHERE.has(model.cost_source ?? "");

/** The unreachable provider of a model. Models name their provider, so a name two providers share counts only if all fail. */
export function failingProvider(providers: OverviewProvider[], model: OverviewModel): OverviewProvider | null {
  const named = providers.filter((provider) => provider.name === model.provider);
  return named.length && named.every((provider) => provider.state === "failing") ? named[0] : null;
}

export function overviewProblems(view: ModelsOverview, locale: Locale = "en"): OverviewProblem[] {
  const providers = view.providers.filter((provider) => provider.state === "failing").map((provider): OverviewProblem => ({
    id: `provider-${provider.id}`, title: `${provider.name} ${text(locale, "is not reachable", "ist nicht erreichbar")}`, detail: provider.error ?? "",
    fix: text(locale, "Open connection", "Verbindung öffnen"), tab: "providers", section: provider.id, rowKey: "",
  }));
  const prices = view.models.filter((model) => !model.provider_off && missingPrice(model)).map((model): OverviewProblem => ({
    id: `price-${model.key}`, title: `${model.label} ${text(locale, "has no price", "hat keinen Preis")}`,
    detail: text(locale, "Its usage and budgets are incomplete.", "Nutzung und Budgets sind unvollständig."),
    fix: text(locale, "Set price", "Preis festlegen"), tab: "modelCatalog", section: model.key, rowKey: model.key,
  }));
  return [...providers, ...prices];
}

export function filterOverviewModels(view: ModelsOverview, filters: OverviewFilters): OverviewModel[] {
  return view.models.filter((model) => (!filters.provider || model.provider === filters.provider)
    && (!filters.problemsOnly || Boolean(failingProvider(view.providers, model)) || (!model.provider_off && missingPrice(model))));
}
