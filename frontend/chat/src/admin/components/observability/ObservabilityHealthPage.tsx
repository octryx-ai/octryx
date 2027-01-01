import { OpsRefresh } from "./OpsRefresh";
import { useOpsText, statusText } from "./opsText";
import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import { checkedTime as formatDateTime } from "./obFormat";
import { EmptyLine } from "../../../layout/EmptyLine";
import { SegmentedTabs } from "../../../layout/SegmentedTabs";
import type { ReadJsonFn } from "../../hooks/useAdminTabLoader.types";
import { formatTime } from "./obFormat";
import { LoadProblem } from "./obList";
import { Badge, type ProjectOption } from "./obUi";
import { rememberRow, useOpsView, useReturnToRow } from "./obView";
import {
  countByStatus, HEALTH_BADGES, HEALTH_ORDER, HEALTH_VIEW, healthList, type HealthListRow, type HealthPayload, type HealthStatus,
} from "./healthModel";
import { healthName, openFixText } from "./healthText";
import { useObLoad } from "./useObLoad";
import "./observability.css";

type Props = { projects: ProjectOption[]; readJson: ReadJsonFn };


// Observability → Health: a roll-up only, the worst first; every row links to the screen that owns the detail.
export function ObservabilityHealthPage({ readJson }: Props) {
  const t = useOpsText();
  const STATUS_NAMES: Record<HealthStatus, string> = { failing: t("Failing", "Ausgefallen"), degraded: t("Degraded", "Eingeschränkt"), unknown: t("Unknown", "Unbekannt"), ok: "OK", disabled: t("Disabled", "Deaktiviert") };
  const { openAdminTab } = useAdminNavigation();
  const { data, error, loading, reload } = useObLoad<HealthPayload>(readJson, "/api/v1/observability/health", t("Health could not be loaded.", "Der Systemzustand konnte nicht geladen werden."));
  const { view, change } = useOpsView("health", HEALTH_VIEW);
  useReturnToRow("health", data !== null);

  const all = data ? healthList(data.groups) : [];
  const counts = countByStatus(all);
  const rows = view.status ? all.filter((row) => row.status === view.status) : all;
  const tabs = [{ key: "", label: t("All", "Alle"), count: all.length },
    ...HEALTH_ORDER.filter((status) => counts[status] || view.status === status)
      .map((status) => ({ key: status as string, label: STATUS_NAMES[status], count: counts[status] ?? 0 }))];

  const open = (row: HealthListRow) => {
    if (!row.link) return;
    rememberRow("health", row.key);
    if (row.link.tab) openAdminTab(row.link.tab);
    else if (row.link.href) window.location.assign(row.link.href);
  };

  return (
    <div className="ob-page" data-testid="observability-health">
      <div className="ob-between">
        {data ? <SegmentedTabs label="Status" size="small" idPrefix="ob-health" value={view.status} tabs={tabs}
          onChange={(status) => change({ status })} /> : <span />}
        <div className="ob-row">
          <span className="ob-muted">{data ? `${t("Checked", "Geprüft")} ${formatDateTime(data.checked_at)}` : loading ? t("Loading health…", "Systemzustand wird geladen…") : ""}</span>
          <OpsRefresh busy={loading} onRefresh={() => void reload()} />
        </div>
      </div>
      {error ? <LoadProblem text={data ? `${error} ${t("Showing the last state.", "Der letzte bekannte Stand wird angezeigt.")}` : error} busy={loading} onRetry={() => void reload()} /> : null}
      {data && rows.length ? <HealthTable rows={rows} onOpen={open} /> : null}
      {data && !rows.length ? (
        <EmptyLine text={all.length ? t("No component has this status.", "Keine Komponente hat diesen Status.") : t("Nothing to check yet.", "Noch keine Komponenten zu prüfen.")}
          action={all.length ? { label: t("Show all", "Alle anzeigen"), onClick: () => change({ status: "" }) } : undefined} />
      ) : null}
    </div>
  );
}

function HealthTable({ rows, onOpen }: { rows: HealthListRow[]; onOpen: (row: HealthListRow) => void }) {
  const t = useOpsText();
  return (
    <table className="admin-panel__table ob-cards" aria-label={t("Components", "Komponenten")}>
      <thead>
        <tr>
          <th>{t("Component", "Komponente")}</th><th>Status</th><th>{t("Since", "Seit")}</th><th>{t("Last check", "Letzte Prüfung")}</th><th>Detail</th>
          <th><span className="ds-visually-hidden">{t("Where it is fixed", "Zur Behebung")}</span></th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.key} data-row-key={row.key}>
            <td data-label={t("Component", "Komponente")}><div><div className="ob-name">{row.component}</div><div className="ob-sub">{healthName(row.group)}</div></div></td>
            <td data-label="Status"><Badge tone={HEALTH_BADGES[row.status][0]}>{statusText(row.status, HEALTH_BADGES[row.status][1])}</Badge></td>
            <td data-label={t("Since", "Seit")}>{row.since ? formatTime(row.since) : "–"}</td>
            <td data-label={t("Last check", "Letzte Prüfung")} className="admin-panel__cell--muted">{row.last_check ? formatTime(row.last_check) : t("Never checked", "Noch nie geprüft")}</td>
            <td data-label="Detail" className="admin-panel__cell--muted">{row.detail || "–"}</td>
            <td data-label={t("Fix", "Behebung")}>
              {row.link ? (
                <button type="button" className="admin-panel__action-btn" onClick={() => onOpen(row)}>{openFixText(row.link.label)}</button>
              ) : null}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
