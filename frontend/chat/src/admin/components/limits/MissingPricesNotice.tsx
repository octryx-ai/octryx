import { useEffect, useState } from "react";

import { text, useLocale } from "../../../i18n/index";
import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import { requestAdminSection } from "../../config/adminPageSection";
import { loadModelsOverview, type OverviewModel } from "../modelsOverview/modelsOverviewModel";
import { missingPrice } from "../modelsOverview/overviewProblems";

const NAMED = 3;

// Models without a price are missing from every "Used" figure on this page; the link opens the first one.
export function MissingPricesNotice() {
  const locale = useLocale();
  const { openAdminTab } = useAdminNavigation();
  const [models, setModels] = useState<OverviewModel[]>([]);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    loadModelsOverview()
      .then((view) => { if (!cancelled) setModels((Array.isArray(view?.models) ? view.models : []).filter((model) => !model.provider_off && missingPrice(model))); })
      .catch(() => { if (!cancelled) setFailed(true); });
    return () => { cancelled = true; };
  }, []);

  if (failed) {
    return (
      <p className="model-catalog__sub" role="status">
        {text(locale, "Whether every model has a price could not be checked; usage may be incomplete.",
          "Es konnte nicht geprüft werden, ob jedes Modell einen Preis hat; der Verbrauch ist möglicherweise unvollständig.")}
      </p>
    );
  }
  if (!models.length) return null;
  const rest = models.length - NAMED;
  return (
    <p className="model-catalog__warn" role="status" data-testid="limits-missing-prices">
      {text(locale, "Usage is incomplete: ", "Der Verbrauch ist unvollständig: ")}{models.length}{" "}
      {models.length === 1 ? text(locale, "model has no price", "Modell hat keinen Preis")
        : text(locale, "models have no price", "Modelle haben keinen Preis")}
      {" "}({models.slice(0, NAMED).map((model) => model.label).join(", ")}{rest > 0 ? text(locale, ` and ${rest} more`, ` und ${rest} weitere`) : ""}).{" "}
      <button type="button" className="ds-link-button"
        onClick={() => { requestAdminSection("modelCatalog", models[0].key); openAdminTab("modelCatalog"); }}>{text(locale, "Set prices in the Model catalog", "Preise im Modellkatalog festlegen")}</button>
    </p>
  );
}
