import { useOpsText } from "./opsText";
import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import type { ReadJsonFn } from "../../hooks/useAdminTabLoader.types";
import { LoadProblem } from "./obList";
import { Segmented, type ProjectOption } from "./obUi";
import { useOpsView } from "./obView";
import { useObLoad } from "./useObLoad";
import { SpendTrend } from "./SpendTrend";
import { rangeLabel, unpricedModels, USAGE_WINDOWS, type UsagePayload, type UsageWindow } from "./usageModel";
import {
  UsageBudgets, UsageByModel, UsageByUser, UsageByWorkspace, UsagePricingWarning, UsageTiles,
} from "./ObservabilityUsageParts";
import "./observability.css";

type Props = { projects: ProjectOption[]; readJson: ReadJsonFn };

const USAGE_VIEW: { window: UsageWindow } = { window: "month" };

// Observability → Usage & costs: spend from usage_events in a window, how much of it is priced, and budgets
// read-only. Prices are set in Runtime → Providers and caps in Runtime → Limits & budgets, never here.
export function ObservabilityUsagePage({ readJson }: Props) {
  const t = useOpsText();
  const { openAdminTab } = useAdminNavigation();
  const { view, change } = useOpsView<{ window: UsageWindow }>("usage", USAGE_VIEW);
  const list = useObLoad<UsagePayload>(readJson, `/api/v1/observability/usage?window=${view.window}`, t("Usage could not be loaded.", "Die Nutzung konnte nicht geladen werden."));
  const { error, loading, reload } = list;
  // Figures of the previous window are never shown under the new one.
  const data = list.current ? list.data : null;
  const tiles = data?.tiles;
  const missing = data ? unpricedModels(data.by_model) : [];

  return (
    <div className="ob-page" data-testid="observability-usage">
      <div className="ob-between">
        <Segmented label={t("Window", "Zeitraum")} options={USAGE_WINDOWS.map((item) => ({ ...item,
          label: t(item.label, item.value === "month" ? "Dieser Monat" : item.value === "7d" ? "7 Tage" : "30 Tage"),
        }))} value={view.window} onChange={(next) => change({ window: next })} />
        <span className="ob-row">
          <span className="ob-muted" role="status">{data ? rangeLabel(data.since, data.until) : loading ? t("Loading usage…", "Nutzung wird geladen…") : ""}</span>
          {/* Operations › Costs: the same money per run, work item and person, next to what it delivered. */}
          <button type="button" className="ob-link" data-testid="usage-costs-link" onClick={() => openAdminTab("operationsCosts")}>
            {t("Costs per run and outcome", "Kosten pro Lauf und Ergebnis")}
          </button>
        </span>
      </div>
      {error ? <LoadProblem text={error} busy={loading} onRetry={() => void reload()} /> : null}
      {data && missing.length ? <UsagePricingWarning data={data} openAdminTab={openAdminTab} /> : null}
      {tiles ? <UsageTiles tiles={tiles} /> : null}
      {data ? <SpendTrend days={data.daily} /> : null}
      {data ? (
        <>
          <div className="ob-two">
            <UsageByModel data={data} openAdminTab={openAdminTab} />
            <UsageByWorkspace data={data} />
          </div>
          <div className="ob-two">
            <UsageByUser data={data} />
            <UsageBudgets data={data} openAdminTab={openAdminTab} />
          </div>
        </>
      ) : null}
    </div>
  );
}
