import { useOpsText } from "../observability/opsText";

import { DataTable } from "../../../layout/DataTable";
import { EmptyLine } from "../../../layout/EmptyLine";
import { SidePanel } from "../../../layout/SidePanel";
import { StatusLabel } from "../../../layout/StatusLabel";
import { SeatCell } from "../../../features/cost/SeatCell";
import { callsText, seatAmountText, seatHeading, unpricedHeading, usdText } from "../../../features/cost/seatEquivalent";
import { TimeText } from "../../../features/format/TimeText";
import {
  accountTitle,
  allowanceStatus,
  allowanceText,
  limitHitsText,
  windowText,
  type SeatPerson,
  type SeatUsageReport,
} from "../../../features/operations/seatUsageModel";

type Labels = SeatUsageReport["labels"];

/** One person's seat usage: the figures, their seat accounts with models, Workspaces and the last allowance. */
export function SeatPersonPanel({ person, report, onClose }: { person: SeatPerson; report: SeatUsageReport; onClose: () => void }) {
  const { labels } = report;
  return (
    <SidePanel title={person.name} subtitle={windowText(report)} onClose={onClose} testId="seat-person-panel">
      <SeatFacts person={person} labels={labels} />
      <SeatAccounts accounts={person.accounts} labels={labels} />
      <SeatWorkspaces workspaces={person.workspaces} labels={labels} />
      <SeatAllowances allowances={person.allowance} />
    </SidePanel>
  );
}

function SeatFacts({ person, labels }: { person: SeatPerson; labels: Labels }) {
  const t = useOpsText();
  return (
    <dl className="seat-usage__facts">
      <div><dt>{seatHeading(labels)}</dt><dd className="seat-usage__amount">{seatAmountText(person.seat) || t("No estimate", "Keine Schätzung")}</dd></div>
      {person.seat.unpricedCalls ? (
        <div data-testid="seat-person-unpriced"><dt>{unpricedHeading(labels)}</dt><dd>{callsText(person.seat.unpricedCalls)}</dd></div>
      ) : null}
      <div><dt>{t("API cost, apart", "API-Kosten separat")}</dt><dd>{usdText(person.apiCostUsd)}</dd></div>
      <div><dt>{t("Seat calls", "Lizenzaufrufe")}</dt><dd>{String(person.seatCalls)}</dd></div>
      <div><dt>{t("Limit hits", "Limit erreicht")}</dt><dd>{limitHitsText(person.limitHits)}</dd></div>
    </dl>
  );
}

function SeatAccounts({ accounts, labels }: { accounts: SeatPerson["accounts"]; labels: Labels }) {
  const t = useOpsText();
  return (
    <section className="seat-usage__section" aria-label={t("Seat accounts", "Lizenzkonten")}>
      <h3 className="seat-usage__title">{t("Seat accounts", "Lizenzkonten")}</h3>
      {accounts.length ? accounts.map((account) => (
        <div className="seat-usage__account" key={account.provider || account.pseudonym} data-testid="seat-account">
          <p className="seat-usage__account-head">
            <span className="seat-usage__account-name">{accountTitle(account)}</span>
            <span className="ops-muted">{callsText(account.calls)}</span>
          </p>
          <DataTable
            label={t(`Models on ${account.label}`, `Modelle auf ${account.label}`)}
            testId="seat-models"
            rows={account.models}
            rowKey={(model) => model.model || model.name}
            empty={{ text: t("No model reported.", "Kein Modell gemeldet.") }}
            columns={[
              { key: "model", header: t("Model", "Modell"), grow: true, clip: "14rem", render: (model) => <span title={model.model}>{model.name}</span> },
              { key: "seat", header: t("Via API (list price)", "Über API (Listenpreis)"), nowrap: true, align: "end",
                render: (model) => <SeatCell figures={model.seat} labels={labels} /> },
              { key: "calls", header: t("Calls", "Aufrufe"), nowrap: true, align: "end", render: (model) => String(model.calls) },
            ]}
          />
        </div>
      )) : <EmptyLine text={t("No seat call in this period.", "Keine Lizenzaufrufe in diesem Zeitraum.")} />}
    </section>
  );
}

function SeatWorkspaces({ workspaces, labels }: { workspaces: SeatPerson["workspaces"]; labels: Labels }) {
  const t = useOpsText();
  return (
    <section className="seat-usage__section" aria-label="Workspaces">
      <h3 className="seat-usage__title">Workspaces</h3>
      <DataTable
        label="Workspaces"
        testId="seat-workspaces"
        rows={workspaces}
        rowKey={(workspace) => workspace.id || workspace.name}
        empty={{ text: t("No Workspace in this period.", "Kein Workspace in diesem Zeitraum.") }}
        columns={[
          { key: "name", header: "Workspace", grow: true, clip: "14rem", render: (workspace) => <span title={workspace.name}>{workspace.name}</span> },
          { key: "seat", header: t("Seat via API (list price)", "Lizenz über API (Listenpreis)"), nowrap: true, align: "end",
            render: (workspace) => <SeatCell figures={{ equivalentUsd: workspace.equivalentUsd, unpricedCalls: 0 }} labels={labels} /> },
          { key: "api", header: t("API cost", "API-Kosten"), nowrap: true, align: "end", render: (workspace) => usdText(workspace.apiCostUsd) },
        ]}
      />
    </section>
  );
}

function SeatAllowances({ allowances }: { allowances: SeatPerson["allowance"] }) {
  const t = useOpsText();
  return (
    <section className="seat-usage__section" aria-label={t("Last allowance", "Letztes Kontingent")}>
      <h3 className="seat-usage__title">{t("Last allowance", "Letztes Kontingent")} <span className="ops-muted">{t("· information only", "· nur zur Information")}</span></h3>
      {allowances.length ? (
        <ul className="seat-usage__allowance">
          {allowances.map((allowance) => {
            const status = allowanceStatus(allowance.status);
            return (
              <li key={allowance.client || allowance.label} data-testid="seat-allowance">
                <span className="seat-usage__account-name">{allowance.label}</span>
                <span>{allowanceText(allowance)}</span>
                {status.label ? <StatusLabel label={status.label} tone={status.tone} /> : null}
                <TimeText className="ops-muted" value={allowance.updatedAt} fallback={t("Not known", "Unbekannt")} />
              </li>
            );
          })}
        </ul>
      ) : <EmptyLine text={t("No allowance reported for this person.", "Für diese Person wurde kein Kontingent gemeldet.")} />}
    </section>
  );
}
