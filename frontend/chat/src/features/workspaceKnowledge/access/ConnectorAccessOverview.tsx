import { useId, useMemo, useState } from "react";
import { formatLocaleDateTime, localTimeZone, text, useLocale } from "../../../i18n/index";
import type { Locale } from "../../../i18n/index";
import { DataTable } from "../../../layout/DataTable";
import type { DataTableColumn } from "../../../layout/DataTable";
import { StatusLabel } from "../../../layout/StatusLabel";
import { reasonText } from "../connectorReasons";
import type { SourceConnector } from "../connectorTypes";
import { sourceAclHref } from "../sourceLinks";
import { sourceName } from "../sources/sourceState";
import { ACCESS_FINDINGS, accessSummary, affectedSources, connectorAccess } from "./connectorAccess";
import type { AccessCount, AccessFinding, ConnectorAccess } from "./connectorAccess";
import {
  countText, FINDING_TONE, findingDetail, findingLabel, servedCountText, summaryText, verifyHint, verifyLabel,
} from "./connectorAccessText";
import type { ReasonWords, VerifyState } from "./connectorAccessText";
import "./connector-access.css";

export type ConnectorAccessOverviewProps = {
  connectors: SourceConnector[];
  workspaceId: string;
  // The listing's may_author; anything else shows nothing. The server checks every action again.
  mayAuthor: boolean;
  // Presentation only: links to the source-permissions switch, which the server limits to platform admins.
  isPlatformAdmin?: boolean;
  selectedKey?: string | null;
  verifyState: (connector: SourceConnector) => VerifyState;
  onOpen: (connector: SourceConnector) => void;
  // The page's own "Sync now".
  onVerify: (connector: SourceConnector) => void;
  reasonWords?: ReasonWords;
};

const englishReason: ReasonWords = (_locale, reason) => reasonText(reason);
// Distinct from the source table's row keys on the same page.
const accessRowKey = (connectorKey: string) => `access:${connectorKey}`;

function Cell({ label, children }: { label: string; children: string }) {
  return <div className="connector-access__cell" data-label={label}><span>{children}</span></div>;
}

function SourceCell({ row, locale }: { row: ConnectorAccess; locale: Locale }) {
  return (
    <div className="connector-access__source">
      <strong>{sourceName(row.connector)}</strong>
      <span className="connector-access__muted">
        {row.lastSyncAt === null ? text(locale, "No sync recorded", "Keine Synchronisierung erfasst")
          : text(locale, `Last sync ${formatLocaleDateTime("en", row.lastSyncAt, localTimeZone())}`,
            `Letzte Synchronisierung ${formatLocaleDateTime("de", row.lastSyncAt, localTimeZone())}`)}
      </span>
    </div>
  );
}

function accessColumns(locale: Locale, reasonWords: ReasonWords): DataTableColumn<ConnectorAccess>[] {
  const counted = (key: string, header: string, read: (row: ConnectorAccess) => AccessCount): DataTableColumn<ConnectorAccess> => ({
    key, header, align: "end", render: (row) => <Cell label={header}>{countText(locale, read(row))}</Cell>,
  });
  const indexed = text(locale, "Indexed", "Indexiert");
  return [
    { key: "source", header: text(locale, "Source", "Quelle"), render: (row) => <SourceCell row={row} locale={locale} /> },
    { key: "findings", header: text(locale, "Findings", "Hinweise"), grow: true, render: (row) => (
      <ul className="connector-access__findings">
        {row.findings.map((finding) => (
          <li key={finding} data-finding={finding}>
            <StatusLabel label={findingLabel(locale, finding)} tone={FINDING_TONE[finding]} />
            <span>{findingDetail(locale, row, finding, reasonWords)}</span>
          </li>
        ))}
      </ul>
    ) },
    counted("withheld", text(locale, "Withheld", "Zurückgehalten"), (row) => row.withheld),
    counted("unresolved", text(locale, "Check failed", "Prüfung fehlgeschlagen"), (row) => row.unresolved),
    { key: "indexed", header: indexed, align: "end", render: (row) => <Cell label={indexed}>{servedCountText(locale, row.served)}</Cell> },
  ];
}

function RowActions({ row, locale, state, onOpen, onVerify }: {
  row: ConnectorAccess; locale: Locale; state: VerifyState;
  onOpen: ConnectorAccessOverviewProps["onOpen"]; onVerify: ConnectorAccessOverviewProps["onVerify"];
}) {
  const name = sourceName(row.connector);
  const open = text(locale, "Open", "Öffnen");
  const verify = verifyLabel(locale, state);
  return (
    <span className="connector-access__actions">
      <button type="button" className="admin-panel__action-btn" aria-label={`${open}: ${name}`} data-testid="access-open"
        onClick={() => onOpen(row.connector)}>{open}</button>
      {/* aria-disabled keeps the keyboard focus on the button while the check runs. */}
      {state === "unsupported" ? null : (
        <button type="button" className="admin-panel__action-btn" aria-label={`${verify}: ${name}`} title={verifyHint(locale, state)}
          aria-disabled={state !== "ready"} data-testid="access-verify"
          onClick={() => { if (state === "ready") onVerify(row.connector); }}>{verify}</button>
      )}
    </span>
  );
}

function FindingFilter({ locale, counts, value, onChange }: {
  locale: Locale; counts: Record<AccessFinding, number>; value: AccessFinding | null; onChange: (finding: AccessFinding | null) => void;
}) {
  return (
    <div className="connector-access__filter" role="group" aria-label={text(locale, "Filter by finding", "Nach Hinweis filtern")}>
      {ACCESS_FINDINGS.map((finding) => (
        <button key={finding} type="button" className="admin-panel__action-btn" aria-pressed={value === finding}
          disabled={counts[finding] === 0 && value !== finding} data-testid={`access-filter-${finding}`}
          onClick={() => onChange(value === finding ? null : finding)}>
          {`${findingLabel(locale, finding)} (${counts[finding]})`}
        </button>
      ))}
    </div>
  );
}

/** Knowledge › Sources, for people who may manage sources: which sources lack items for access reasons, and what to do. */
export function ConnectorAccessOverview({
  connectors, workspaceId, mayAuthor, isPlatformAdmin = false, selectedKey = null, verifyState, onOpen, onVerify, reasonWords = englishReason,
}: ConnectorAccessOverviewProps) {
  const locale = useLocale();
  const titleId = useId();
  const [finding, setFinding] = useState<AccessFinding | null>(null);
  const rows = useMemo(() => (mayAuthor ? connectors.map(connectorAccess) : []), [connectors, mayAuthor]);
  if (mayAuthor !== true || !rows.length) return null;
  const summary = accessSummary(rows);
  const notEnforced = rows.some((row) => row.enforced === false && row.findings.includes("withheld"));
  return (
    <section className="admin-panel__card connector-access" aria-labelledby={titleId} data-testid="connector-access">
      <h3 id={titleId} className="ds-card__title">{text(locale, "Source access", "Zugriff auf Quellen")}</h3>
      <p data-testid="access-summary">{summaryText(locale, summary)}</p>
      {summary.affected ? (
        <>
          <p data-testid="access-totals">
            {`${text(locale, "Items withheld", "Zurückgehaltene Elemente")}: ${countText(locale, summary.withheld)} · `
              + `${text(locale, "Permission checks failed", "Fehlgeschlagene Berechtigungsprüfungen")}: ${countText(locale, summary.unresolved)}`}
          </p>
          <FindingFilter locale={locale} counts={summary.counts} value={finding} onChange={setFinding} />
          <DataTable<ConnectorAccess> label={text(locale, "Sources with access findings", "Quellen mit Hinweisen zum Zugriff")}
            columns={accessColumns(locale, reasonWords)} rows={affectedSources(rows, finding)} testId="access-table"
            rowKey={(row) => accessRowKey(row.connector.connector_key)} selectedKey={selectedKey === null ? null : accessRowKey(selectedKey)}
            empty={{ text: text(locale, "No source has this finding now.", "Derzeit hat keine Quelle diesen Hinweis.") }}
            rowMenu={(row) => <RowActions row={row} locale={locale} state={verifyState(row.connector)} onOpen={onOpen} onVerify={onVerify} />} />
          <p className="connector-access__muted">
            {text(locale, "Check permissions runs the source's normal sync, in steps for a large source. It changes no permissions in the source or this Workspace.",
              "„Berechtigungen prüfen“ startet die normale Synchronisierung der Quelle, bei großen Quellen in Schritten. Berechtigungen in der Quelle oder im Workspace ändert das nicht.")}
          </p>
        </>
      ) : null}
      {notEnforced && isPlatformAdmin ? (
        <a className="ds-link-button" href={sourceAclHref(workspaceId)} data-testid="access-acl-link">
          {text(locale, "Review source permissions for this Workspace", "Quellberechtigungen dieses Workspace ansehen")}
        </a>
      ) : null}
    </section>
  );
}
