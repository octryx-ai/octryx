import { useOpsText } from "./opsText";
// The parts of Observability → Usage & costs: the pricing warning, the tiles and the four tables.
import type { AdminNavigation } from "../../../features/navigation/adminNavigation";
import { Badge } from "./obUi";
import { formatCount, formatMoney } from "./obFormat";
import { budgetLimitLabel, budgetScopeLabel, budgetsByUse, percent, unpricedModels, unpricedShare, type UsagePayload } from "./usageModel";

type OpenTab = AdminNavigation["openAdminTab"];

function Meter({ value }: { value: number | null }) {
  const t = useOpsText();
  if (value === null) return null;
  return (
    <div className={`ob-meter ${value >= 80 ? "ob-meter--warn" : ""}`} role="meter" aria-valuenow={Math.min(100, value)}
      aria-valuemin={0} aria-valuemax={100} aria-label={`${value} % ${t("used", "genutzt")}`}>
      <span style={{ width: `${Math.min(100, value)}%` }} />
    </div>
  );
}

// Platform-billed tokens without a price: which models, what that means for caps, and where to set a price.
export function UsagePricingWarning({ data, openAdminTab }: { data: UsagePayload; openAdminTab: OpenTab }) {
  const t = useOpsText();
  const missing = unpricedModels(data.by_model);
  const share = data.tiles ? unpricedShare(data.tiles) : 0;
  return (
    <div className="ob-warn" data-testid="usage-pricing-warning">
      {percent(share)} {t("of platform-billed tokens in this window have", "der über die Plattform abgerechneten Tokens haben in diesem Zeitraum")} <b>{t("no price", "keinen Preis")}</b> (
      {missing.map((row, index) => (
        <span key={`${row.provider}-${row.model}`}>
          {index ? ", " : ""}<span className="admin-policy-inline-code">{row.model}</span>
        </span>
      ))}
      {t("). They count as $0 here, so the real spend is higher.", "). Sie zählen hier als 0 USD. Die tatsächlichen Kosten liegen höher.")}{" "}
      {data.unpriced_policy === "block"
        ? t("While a cost cap is active, new runs on an unpriced model are refused until it has a price.", "Bei aktivem Kostenlimit sind neue Läufe mit einem Modell ohne Preis gesperrt, bis ein Preis hinterlegt ist.")
        : t("Cost caps cannot stop them.", "Kostenlimits können sie nicht stoppen.")}{" "}
      <button type="button" className="ob-link" onClick={() => openAdminTab("providers")}>
        {t("Set a price in Runtime → Providers", "Preis unter Laufzeit → Anbieter festlegen")}
      </button>
    </div>
  );
}

export function UsageTiles({ tiles }: { tiles: UsagePayload["tiles"] }) {
  const t = useOpsText();
  return (
    <div className="ob-tiles">
      <div className="ob-tile"><b>{t("Spend (priced)", "Kosten mit Preisangabe")}</b><strong>{formatMoney(tiles.spend)}</strong>
        <span>{tiles.unpriced_tokens > 0 ? t("incomplete: tokens without a price are missing here", "Unvollständig. Tokens ohne Preis fehlen hier.") : t("platform-billed models with a price", "über die Plattform abgerechnete Modelle mit Preis")}</span></div>
      <div className="ob-tile">
        <b>{t("Priced coverage", "Preisabdeckung")}</b><strong>{percent(tiles.priced_coverage)}</strong>
        <span>
          {tiles.priced_coverage !== null && tiles.priced_coverage < 1
            ? <Badge tone="attention">{t("! below 100 %", "! unter 100 %")}</Badge> : null} {t("of platform-billed tokens", "der über die Plattform abgerechneten Tokens")}
        </span>
      </div>
      <div className="ob-tile"><b>Tokens</b><strong>{formatCount(tiles.tokens)}</strong><span>{t("incl.", "davon")} {formatCount(tiles.cache_tokens)} {t("cached", "im Cache")}</span></div>
      <div className="ob-tile"><b>{t("Active users", "Aktive Benutzer")}</b><strong>{formatCount(tiles.active_users)}</strong><span>{t("with at least one model call", "mit mindestens einem Modellaufruf")}</span></div>
    </div>
  );
}

export function UsageByModel({ data, openAdminTab }: { data: UsagePayload; openAdminTab: OpenTab }) {
  const t = useOpsText();
  return (
    <div className="admin-panel__card">
      <div className="admin-panel__section-header"><span>{t("By model", "Nach Modell")}</span></div>
      <table className="admin-panel__table ob-cards">
        <thead><tr><th>{t("Model", "Modell")}</th><th className="ob-num">Tokens</th><th className="ob-num">{t("Cost", "Kosten")}</th><th>{t("Pricing", "Preisangabe")}</th></tr></thead>
        <tbody>
          {data.by_model.map((row) => (
            <tr key={`${row.provider}-${row.model}`}>
              <td data-label={t("Model", "Modell")}><div>{row.model || t("unknown", "unbekannt")}</div><div className="ob-sub">{row.provider}</div></td>
              <td data-label="Tokens" className="ob-num">{formatCount(row.tokens)}</td>
              <td data-label={t("Cost", "Kosten")} className="ob-num">{row.pricing === "unpriced" ? "–" : formatMoney(row.cost)}</td>
              <td data-label={t("Pricing", "Preisangabe")}>
                {row.pricing === "unpriced" ? (
                  <span className="ob-row"><Badge tone="attention">{t("! no price", "! kein Preis")}</Badge>
                    <button type="button" className="ob-link" onClick={() => openAdminTab("providers")}>{t("Set", "Festlegen")}</button></span>
                ) : row.pricing === "not_billed" ? <Badge tone="neutral">{t("seat · not billed", "Lizenz · nicht abgerechnet")}</Badge> : <Badge tone="active">{t("✓ priced", "✓ Preis erfasst")}</Badge>}
              </td>
            </tr>
          ))}
          {!data.by_model.length ? <tr><td colSpan={4} className="admin-panel__cell--muted">{t("No model calls in this window.", "Keine Modellaufrufe in diesem Zeitraum.")}</td></tr> : null}
        </tbody>
      </table>
    </div>
  );
}

export function UsageByWorkspace({ data }: { data: UsagePayload }) {
  const t = useOpsText();
  return (
    <div className="admin-panel__card">
      <div className="admin-panel__section-header"><span>{t("By Workspace", "Nach Workspace")}</span></div>
      <table className="admin-panel__table ob-cards">
        <thead><tr><th>Workspace</th><th className="ob-num">{t("Runs", "Läufe")}</th><th className="ob-num">{t("Cost", "Kosten")}</th><th>Budget</th></tr></thead>
        <tbody>
          {data.by_workspace.map((row) => (
            <tr key={row.workspace_id ?? "none"}>
              <td data-label="Workspace">{row.workspace_name ?? t("No Workspace", "Kein Workspace")}</td>
              <td data-label={t("Runs", "Läufe")} className="ob-num">{formatCount(row.runs)}</td>
              <td data-label={t("Cost", "Kosten")} className="ob-num">{formatMoney(row.cost)}</td>
              <td data-label="Budget">
                {row.budget ? (
                  <><Meter value={row.budget.percent} />
                    <div className="ob-sub">{row.budget.percent ?? "–"} {t("% of", "% von")} {formatMoney(row.budget.limit)} {t("/ month", "/ Monat")}</div></>
                ) : <span className="ob-muted">{t("no budget", "kein Budget")}</span>}
              </td>
            </tr>
          ))}
          {!data.by_workspace.length ? <tr><td colSpan={4} className="admin-panel__cell--muted">{t("No usage in this window.", "Keine Nutzung in diesem Zeitraum.")}</td></tr> : null}
        </tbody>
      </table>
    </div>
  );
}

export function UsageByUser({ data }: { data: UsagePayload }) {
  const t = useOpsText();
  return (
    <div className="admin-panel__card">
      <div className="admin-panel__section-header"><span>{t("By user (top 5)", "Nach Benutzer (Top 5)")}</span></div>
      <table className="admin-panel__table ob-cards">
        <thead><tr><th>{t("User", "Benutzer")}</th><th className="ob-num">{t("Runs", "Läufe")}</th><th className="ob-num">{t("Cost", "Kosten")}</th></tr></thead>
        <tbody>
          {data.by_user.map((row) => (
            <tr key={row.user_id}>
              <td data-label={t("User", "Benutzer")}>{row.user_name}</td>
              <td data-label={t("Runs", "Läufe")} className="ob-num">{formatCount(row.runs)}</td>
              <td data-label={t("Cost", "Kosten")} className="ob-num">{formatMoney(row.cost)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function UsageBudgets({ data, openAdminTab }: { data: UsagePayload; openAdminTab: OpenTab }) {
  const t = useOpsText();
  return (
    <div className="admin-panel__card">
      <div className="admin-panel__section-header">
        <span>{t("Limits & budgets", "Limits und Budgets")}</span>
        <button type="button" className="ob-link" onClick={() => openAdminTab("runtimeLimits")}>{t("Edit in Models › Budgets", "Unter Modelle › Budgets bearbeiten")}</button>
      </div>
      <table className="admin-panel__table ob-cards">
        <thead><tr><th>Limit</th><th>{t("Scope", "Geltungsbereich")}</th><th className="ob-num">{t("Cap", "Obergrenze")}</th><th>{t("Used", "Genutzt")}</th></tr></thead>
        <tbody>
          {budgetsByUse(data.budgets).map((row) => (
            <tr key={`${row.limit}-${row.scope}`}>
              <td data-label="Limit">{budgetLimitLabel(row.limit)}</td>
              <td data-label={t("Scope", "Geltungsbereich")}>{budgetScopeLabel(row)}</td>
              <td data-label={t("Cap", "Obergrenze")} className="ob-num">{row.cap ? formatMoney(row.cap) : t("off", "aus")}</td>
              <td data-label={t("Used", "Genutzt")}>
                <Meter value={row.percent} />
                {(row.percent ?? 0) >= 80 ? <Badge tone="attention">{(row.percent ?? 0) >= 100 ? t("! cap reached", "! Limit erreicht") : t("! close to the cap", "! Limit fast erreicht")}</Badge> : null}
                <div className="ob-sub">{row.limit === "Monthly" ? formatMoney(row.used) : `${t("highest in window", "Höchstwert im Zeitraum")} ${formatMoney(row.used)}`}</div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
