import { useCallback, useEffect, useState } from "react";

import { getLocale, text as t, useLocale, type Locale } from "../../../i18n/index";
import { DataTable, type DataTableColumn } from "../../../layout/DataTable";
import { listFunctions, loadAudit } from "./workRolesApi";
import { auditChanges, auditSentence, errorView, type ErrorView } from "./workRolesModel";
import { Card, ErrorLine } from "./WorkRolesParts";
import type { AuditEvent, WorkFunction } from "./workRolesTypes";
import "./workRoles.css";

const PAGE = 50;

function when(at: string, locale: Locale): string {
  const date = new Date(at);
  // English keeps the browser's own date format.
  return Number.isNaN(date.getTime()) ? at : date.toLocaleString(locale === "de" ? "de-DE" : undefined, { dateStyle: "medium", timeStyle: "short" });
}

function auditColumns(functions: WorkFunction[], locale: Locale): DataTableColumn<AuditEvent>[] {
  return [
    { key: "at", header: t(locale, "When", "Wann"), nowrap: true, width: "11rem", render: (event) => <span className="wr-muted">{when(event.at, locale)}</span> },
    { key: "who", header: t(locale, "Who", "Wer"), nowrap: true, width: "10rem", render: (event) => event.actor.label },
    { key: "what", header: t(locale, "What", "Was"), grow: true, minWidth: "18rem", render: (event) => {
      const changes = auditChanges(event, functions, locale);
      return (
        <span className="wr-audit-what">
          <span>{auditSentence(event, locale)}</span>
          {changes.map((line) => <span key={line} className="wr-audit-change">{line}</span>)}
        </span>
      );
    } },
    { key: "reason", header: t(locale, "Reason", "Begründung"), clip: "18rem", render: (event) => event.reason
      ? <span title={event.reason}>{event.reason}</span> : <span className="wr-muted">{t(locale, "No reason given", "Keine Begründung angegeben")}</span> },
  ];
}

// Admin › People & sign-in › Roles & functions › Changes: every edit of roles, functions, assignments, the switch
// and the SSO mapping (contract §3.5), newest first, with "Show older" following next_before.
export function WorkRolesAuditPage() {
  const locale = useLocale();
  const [events, setEvents] = useState<AuditEvent[] | null>(null);
  const [next, setNext] = useState<string | null>(null);
  const [functions, setFunctions] = useState<WorkFunction[]>([]);
  const [error, setError] = useState<ErrorView | null>(null);
  const [busy, setBusy] = useState(false);

  const fetchPage = useCallback(async (before: string | null) => {
    setBusy(true);
    try {
      const page = await loadAudit({ before, limit: PAGE });
      setEvents((current) => (before && current ? [...current, ...page.events] : page.events));
      setNext(page.next_before);
      setError(null);
    } catch (failure) {
      // Unread stays unread: only an answer may say there is no change.
      const spoken = getLocale();
      setError(errorView(failure, t(spoken, "The change log could not be loaded.", "Das Änderungsprotokoll konnte nicht geladen werden."), spoken));
    } finally {
      setBusy(false);
    }
  }, []);
  useEffect(() => {
    void fetchPage(null);
    listFunctions().then(setFunctions).catch(() => undefined);
  }, [fetchPage]);

  return (
    <div className="wr-page" data-testid="work-roles-audit">
      <ErrorLine error={events === null ? error : null} />
      <Card title={t(locale, "Changes to roles", "Änderungen an Rollen")}
        meta={t(locale, "Who changed which role, function, assignment or setting, with the reason and what it was before.",
          "Wer welche Rolle, Funktion, Zuweisung oder Einstellung geändert hat, mit Begründung und vorherigem Wert.")}>
        <DataTable<AuditEvent>
          label={t(locale, "Role changes", "Rollenänderungen")} rows={events ?? []} loading={events === null && !error}
          loadingLabel={t(locale, "changes", "Änderungen")} rowKey={(event) => event.id}
          empty={events === null
            ? { text: t(locale, "The changes are not known yet.", "Die Änderungen sind noch nicht bekannt."),
              action: { label: t(locale, "Try again", "Erneut versuchen"), onClick: () => void fetchPage(null) } }
            : { text: t(locale, "No change yet.", "Noch keine Änderung.") }}
          columns={auditColumns(functions, locale)}
        />
        <ErrorLine error={events === null ? null : error} />
        {next ? (
          <div className="wr-more">
            <button type="button" className="ds-btn" disabled={busy} data-testid="audit-older" onClick={() => void fetchPage(next)}>
              {busy ? t(locale, "Loading…", "Wird geladen…") : t(locale, "Show older changes", "Ältere Änderungen anzeigen")}
            </button>
          </div>
        ) : null}
      </Card>
    </div>
  );
}
