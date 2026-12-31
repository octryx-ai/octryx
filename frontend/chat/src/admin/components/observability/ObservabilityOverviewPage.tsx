import { OpsRefresh } from "./OpsRefresh";
import { useOpsText, statusText } from "./opsText";
import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import { checkedTime as formatDateTime } from "./obFormat";
import type { AdminTab } from "../../../features/governance/adminPanelTypes.governance";
import type { ReadJsonFn } from "../../hooks/useAdminTabLoader.types";
import { HEALTH_BADGES, type HealthLink, type HealthStatus } from "./healthModel";
import { healthName } from "./healthText";
import { formatMoney } from "./obFormat";
import { LoadProblem } from "./obList";
import { Badge, type ProjectOption } from "./obUi";
import { presetOpsView, rememberRow, useReturnToRow, type OpsView } from "./obView";
import {
  attentionBreakdown, attentionKey, coverageText, decisionsBreakdown, sortAttention, type AttentionItem, type OverviewPayload,
} from "./overviewModel";
import { useObLoad } from "./useObLoad";
import "./observability.css";

type Props = { projects: ProjectOption[]; readJson: ReadJsonFn };
type OpenPage = (tab: AdminTab, view?: { page: string; filters: OpsView }) => void;

const healthFilter = (status: HealthStatus | "") => ({ page: "health", filters: { status: status === "ok" ? "" : status } });

// Observability → Overview: needs attention, then health, spend this month and decisions today. Every item
// links to the screen that owns it; nothing is decided here.
export function ObservabilityOverviewPage({ readJson }: Props) {
  const t = useOpsText();
  const { openAdminTab } = useAdminNavigation();
  const { data, error, loading, reload } = useObLoad<OverviewPayload>(readJson, "/api/v1/observability/overview", t("The overview could not be loaded.", "Die Übersicht konnte nicht geladen werden."));
  useReturnToRow("overview", data !== null);

  const openPage: OpenPage = (tab, view) => {
    if (view) presetOpsView(view.page, view.filters);
    openAdminTab(tab);
  };
  const openItem = (item: AttentionItem) => {
    rememberRow("overview", attentionKey(item));
    const link: HealthLink = item.link;
    if (link?.tab) openAdminTab(link.tab);
    else if (link?.href) window.location.assign(link.href);
  };

  return (
    <div className="ob-page" data-testid="observability-overview">
      <div className="ob-between">
        <span className="ob-muted">{data ? `${t("Checked", "Geprüft")} ${formatDateTime(data.checked_at)}` : loading ? t("Loading the overview…", "Übersicht wird geladen…") : ""}</span>
        <OpsRefresh busy={loading} onRefresh={() => void reload()} />
      </div>
      {error ? <LoadProblem text={data ? `${error} ${t("Showing the last state.", "Der letzte bekannte Stand wird angezeigt.")}` : error} busy={loading} onRetry={() => void reload()} /> : null}
      {/* With nothing to do the tile says so; the card would only repeat it. */}
      {data?.attention.length ? <AttentionCard data={data} onOpen={openItem} /> : null}
      {data ? <OverviewTiles data={data} openPage={openPage} /> : null}
      {data ? <HealthStripCard data={data} openPage={openPage} /> : null}
    </div>
  );
}

function OverviewTiles({ data, openPage }: { data: OverviewPayload; openPage: OpenPage }) {
  const t = useOpsText();
  const { summary } = data.health;
  const worst = (["failing", "degraded", "unknown"] as const).find((status) => summary[status]);
  const month = new Date(data.spend.since).toLocaleDateString(t("en-GB", "de-DE"), { month: "long", timeZone: "UTC" });
  const attention = (
    <><b>{t("Needs attention", "Handlungsbedarf")}</b><strong>{data.attention.length}</strong><span>{attentionBreakdown(data.attention)}</span></>
  );
  return (
    <div className="ob-tiles">
      {data.attention.length ? (
        <button type="button" className="ob-tile" onClick={() => document.getElementById("overview-attention")?.scrollIntoView({ behavior: "smooth" })}>
          {attention}
        </button>
      ) : <div className="ob-tile">{attention}</div>}
      <button type="button" className="ob-tile" onClick={() => openPage("observabilityHealth", healthFilter(worst ?? ""))}>
        <b>{t("Health", "Systemzustand")}</b>
        <strong>
          {worst
            ? <Badge tone={HEALTH_BADGES[worst][0]}>{`${HEALTH_BADGES[worst][1].split(" ")[0]} ${summary[worst]} ${statusText(worst)}`}</Badge>
            : summary.ok ? <Badge tone="active">✓ OK</Badge>
              : <Badge tone="neutral">{t("No active checks", "Keine aktiven Prüfungen")}</Badge>}
        </strong>
        <span>{summary.degraded} {t("degraded ·", "eingeschränkt ·")} {summary.unknown} {t("unknown ·", "unbekannt ·")} {summary.ok} ok</span>
      </button>
      <button type="button" className="ob-tile" onClick={() => openPage("usage", { page: "usage", filters: { window: "month" } })}>
        <b>{t("Spend ·", "Kosten ·")} {month}</b><strong>{formatMoney(data.spend.month_spend)}</strong>
        <span>{coverageText(data.spend.priced_coverage)}</span>
      </button>
      <button type="button" className="ob-tile" onClick={() => openPage("observabilityDecisions", { page: "decisions", filters: { windowHours: 24 } })}>
        <b>{t("Decisions · today", "Entscheidungen · heute")}</b><strong>{data.decisions_today.total}</strong>
        <span>{decisionsBreakdown(data.decisions_today.by_outcome)}</span>
      </button>
    </div>
  );
}

function AttentionCard({ data, onOpen }: { data: OverviewPayload; onOpen: (item: AttentionItem) => void }) {
  const t = useOpsText();
  return (
    <div className="admin-panel__card" id="overview-attention">
      <div className="admin-panel__section-header">
        <span>{t("Needs attention", "Handlungsbedarf")}</span>
      </div>
      <div className="ob-list">
        {sortAttention(data.attention).map((item, index) => (
          <div className="ob-item" key={`${item.title}-${index}`} data-row-key={attentionKey(item)}>
            <span><Badge tone={item.severity}>{item.label}</Badge><div className="ob-sub">{item.age}</div></span>
            <div><div className="ob-name">{item.title}</div><p>{item.cause}</p></div>
            <button type="button" className="admin-panel__action-btn" onClick={() => onOpen(item)}>{item.action} →</button>
          </div>
        ))}
      </div>
    </div>
  );
}

function HealthStripCard({ data, openPage }: { data: OverviewPayload; openPage: OpenPage }) {
  const t = useOpsText();
  return (
    <div className="admin-panel__card">
      <div className="admin-panel__section-header">
        <span>{t("Health at a glance", "Systemzustand im Überblick")}</span>
        <button type="button" className="ob-link" onClick={() => openPage("observabilityHealth", healthFilter(""))}>{t("Open Health", "Systemzustand öffnen")}</button>
      </div>
      <div className="ob-strip">
        {data.health.strip.map((entry) => (
          <button type="button" key={entry.key} onClick={() => openPage("observabilityHealth", healthFilter(entry.status))}>
            <b>{healthName(entry.label)}</b>
            <Badge tone={HEALTH_BADGES[entry.status][0]}>
              {entry.status === "ok" || !entry.counts[entry.status]
                ? statusText(entry.status, HEALTH_BADGES[entry.status][1])
                : `${HEALTH_BADGES[entry.status][1].split(" ")[0]} ${entry.counts[entry.status]} ${statusText(entry.status)}`}
            </Badge>
            {/* The server sends "–" when it has nothing to add; a lone dash is not shown. */}
            {entry.detail && entry.detail.trim() !== "–" ? <span className="ob-muted">{entry.detail}</span> : null}
          </button>
        ))}
      </div>
    </div>
  );
}
