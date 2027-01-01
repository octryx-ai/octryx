import { issueField, issuePack } from "../../providers/workSources";
import type { ReactNode } from "react";

import { text, useLocale, type Locale } from "../../i18n/index";
import { automationMode, automationPolicySource, automationReasons, itemTime, sourceTabText } from "./WorkItemDetailText";
import type { WorkItem, WorkItemLifecycle } from "./workItemTypes";
import { asArray, isHttpUrl, isRecord, stringifyValue } from "./workItemDetailValues";

// The detail's read-only blocks: lifecycle, automation, external activity, source mapping and the shared section /
// key-value markup.

export function LifecycleSummary({ lifecycle, item }: { lifecycle: WorkItemLifecycle | null; item: WorkItem }) {
  const locale = useLocale();
  if (!lifecycle) {
    return <p className="work-detail__empty" role="status">{text(locale, "Loading lifecycle links...", "Ablauf wird geladen…")}</p>;
  }
  const active = lifecycle.active_agent_session;
  const previous = issuePack?.issue && issueField(lifecycle.links, issuePack.issue.url);
  const sourceUrl = lifecycle.links.source_url ?? (typeof previous === "string" ? previous : null);
  return (
    <div className="work-detail__stack">
      <div className="work-detail__status-strip">
        <ExternalEvidenceLink href={sourceUrl} label={sourceTabText(locale, item.source_type)} />
        <ExternalEvidenceLink href={lifecycle.links.coding_url} label={text(locale, "Coding cockpit", "Coding-Cockpit")} />
        <ExternalEvidenceLink href={active?.chat_url || lifecycle.links.active_chat_url} label={text(locale, "Task chat", "Aufgaben-Chat")} />
        <span>
          {active
            ? `${active.status || text(locale, "unknown", "unbekannt")} · ${active.run_status || text(locale, "run pending", "Lauf ausstehend")}`
            : text(locale, "No task chat yet", "Noch kein Aufgaben-Chat")}
        </span>
      </div>
      <dl className="work-detail__kv-grid">
        <DetailKeyValue label={text(locale, "Work item", "Vorgang")} value={item.source_key} />
        <DetailKeyValue label={text(locale, "Agent sessions", "Agent-Sitzungen")} value={lifecycle.agent_sessions.length} />
        <DetailKeyValue label="Branches" value={lifecycle.branches.length} />
        <DetailKeyValue label={text(locale, "Pull requests", "Pull Requests")} value={lifecycle.pull_requests.length} />
      </dl>
      <LifecycleBranchList branches={lifecycle.branches} locale={locale} />
      <LifecycleAgentSessionList sessions={lifecycle.agent_sessions} locale={locale} />
    </div>
  );
}

function LifecycleBranchList({ branches, locale }: { branches: WorkItemLifecycle["branches"]; locale: Locale }) {
  if (branches.length === 0) {
    return <p className="work-detail__empty">{text(locale, "No governed branch captured yet.", "Noch kein verwalteter Branch erfasst.")}</p>;
  }
  return (
    <ul className="work-detail__object-list">
      {branches.map((branch) => (
        <li key={branch.change_unit_id}>
          <strong>{branch.repository_name}</strong>
          <div>
            <ExternalEvidenceLink href={branch.branch_url} label={branch.branch_name || text(locale, "No branch", "Kein Branch")} />
            {" · "}
            <ExternalEvidenceLink href={branch.pull_request_url} label={branch.pull_request_url ? "PR" : text(locale, "No PR", "Kein PR")} />
            {" · "}
            {branch.status}
          </div>
        </li>
      ))}
    </ul>
  );
}

function LifecycleAgentSessionList({ sessions, locale }: { sessions: WorkItemLifecycle["agent_sessions"]; locale: Locale }) {
  if (sessions.length === 0) {
    return (
      <p className="work-detail__empty">
        {text(locale, "No coding agent chat session captured yet.", "Noch keine Chat-Sitzung eines Coding-Agenten erfasst.")}
      </p>
    );
  }
  return (
    <ul className="work-detail__object-list">
      {sessions.map((session) => (
        <li key={session.id}>
          <ExternalEvidenceLink href={session.chat_url} label={session.restart
            ? text(locale, "Restarted task chat", "Neu gestarteter Aufgaben-Chat") : text(locale, "Task chat", "Aufgaben-Chat")} />
          <div>
            {[session.status, session.run_status, session.started_at ? itemTime(locale, session.started_at) : ""].filter(Boolean).join(" · ")}
          </div>
        </li>
      ))}
    </ul>
  );
}

export function AutomationEligibility({ item }: { item: WorkItem }) {
  const locale = useLocale();
  const eligibility = item.automation_eligibility;
  if (!eligibility) {
    return (
      <p className="work-detail__empty">
        {text(locale, "No automation eligibility was calculated for this Work Item.", "Für diesen Vorgang wurde keine Automatisierungsfreigabe berechnet.")}
      </p>
    );
  }
  const yesNo = (value: boolean) => (value ? text(locale, "Yes", "Ja") : text(locale, "No", "Nein"));
  return (
    <dl className="work-detail__kv-grid">
      <DetailKeyValue label={text(locale, "Requested by label", "Per Label angefordert")} value={yesNo(eligibility.requested)} />
      <DetailKeyValue label={text(locale, "Can start", "Darf starten")} value={yesNo(eligibility.can_start)} />
      <DetailKeyValue label={text(locale, "Mode", "Modus")} value={automationMode(locale, eligibility.mode)} />
      <DetailKeyValue label={text(locale, "Trigger labels", "Auslösende Labels")} value={eligibility.trigger_labels} />
      <DetailKeyValue label={text(locale, "Matched labels", "Zutreffende Labels")} value={eligibility.matched_labels} />
      <DetailKeyValue label={text(locale, "Blocking reasons", "Blockierende Gründe")} value={automationReasons(locale, eligibility.blocking_reasons)} />
      <DetailKeyValue label={text(locale, "Review reasons", "Gründe für die Prüfung")} value={automationReasons(locale, eligibility.review_reasons)} />
      <DetailKeyValue label={text(locale, "Policy source", "Herkunft der Regel")} value={automationPolicySource(locale, eligibility.policy_source)} />
    </dl>
  );
}

export function DetailSection({ title, children, id }: { title: string; children: ReactNode; id?: string }) {
  return (
    <section className="work-detail__section" id={id}>
      <h3>{title}</h3>
      {children}
    </section>
  );
}

/** A section that starts folded: support context that does not decide the next step. */
export function DetailDisclosure({ title, children, testId }: { title: string; children: ReactNode; testId?: string }) {
  return (
    <section className="work-detail__section">
      <details className="work-detail__disclosure" data-testid={testId}>
        <summary><h3>{title}</h3></summary>
        <div className="work-detail__disclosure-body">{children}</div>
      </details>
    </section>
  );
}

export function DetailKeyValue({ label, value }: { label: string; value: unknown }) {
  return (
    <div className="work-detail__kv">
      <dt>{label}</dt>
      <dd>{stringifyValue(value)}</dd>
    </div>
  );
}

export function ObjectList({ values, emptyText }: { values: unknown[]; emptyText: string }) {
  if (values.length === 0) return <p className="work-detail__empty">{emptyText}</p>;
  return (
    <ul className="work-detail__object-list">
      {values.map((value, index) => (
        <li key={`${index}-${stringifyValue(value).slice(0, 40)}`}>{stringifyValue(value)}</li>
      ))}
    </ul>
  );
}

export function ExternalActivity({ values }: { values: unknown[] }) {
  const locale = useLocale();
  if (values.length === 0) {
    return <p className="work-detail__empty">{text(locale, "No external watcher activity captured.", "Keine externe Aktivität erfasst.")}</p>;
  }
  return (
    <ul className="work-detail__object-list">
      {values.map((value, index) => <ExternalEvent key={index} value={value} locale={locale} />)}
    </ul>
  );
}

function ExternalEvent({ value, locale }: { value: unknown; locale: Locale }) {
  const record = isRecord(value) ? value : {};
  const part = (key: string): Record<string, unknown> => {
    const inner = record[key];
    return isRecord(inner) ? inner : {};
  };
  const [issue, page, document, repository] = ["issue", "page", "document", "repository"].map(part);
  const ruleDecisions = asArray(record.rule_decisions);
  const resultingActions = asArray(record.resulting_actions);
  const joined = (entries: unknown[]) => entries.map(stringifyValue).filter((entry) => entry !== "-").join(" · ");
  const title = joined([record.event_type, issue.key, page.title || page.id, document.key || document.title,
    repository.slug || repository.name, record.branch]);
  const received = typeof record.received_at === "string" ? itemTime(locale, record.received_at) : record.received_at;
  const effect = record.requires_replan ? text(locale, "Requires replan", "Neue Planung nötig")
    : record.source_evidence_stale ? text(locale, "Source evidence stale", "Quellnachweise veraltet") : text(locale, "Linked", "Verknüpft");
  return (
    <li>
      <strong>{title || text(locale, "External event", "Externes Ereignis")}</strong>
      <div>{joined([record.source, record.actor, received])}</div>
      <div>{effect}</div>
      <div>{text(locale, "Linked session", "Verknüpfte Sitzung")}: {stringifyValue(record.event_id)}</div>
      {resultingActions.length > 0 ? <div>{text(locale, "Actions", "Aktionen")}: {resultingActions.map(stringifyValue).join(", ")}</div> : null}
      {ruleDecisions.length > 0 ? (
        <details className="work-detail__raw">
          <summary>{text(locale, "Rule decisions", "Regelentscheidungen")}</summary>
          <pre>{JSON.stringify(ruleDecisions, null, 2)}</pre>
        </details>
      ) : null}
    </li>
  );
}

export function MappingGrid({ groups }: { groups: Array<{ title: string; values: string[] }> }) {
  return (
    <div className="work-detail__mapping">
      {groups.map((group) => (
        <div key={group.title}>
          <h4>{group.title}</h4>
          <ul>
            {group.values.map((value) => (
              <li key={value}>{value}</li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

export function FutureData({ value }: { value: unknown }) {
  const locale = useLocale();
  const values = asArray(value);
  if (values.length > 0) return <ObjectList values={values} emptyText="" />;
  if (isRecord(value) && Object.keys(value).length > 0) {
    return <pre className="work-detail__compact-json">{JSON.stringify(value, null, 2)}</pre>;
  }
  return <p className="work-detail__empty">{text(locale, "Not captured yet.", "Noch nicht erfasst.")}</p>;
}

export function ExternalEvidenceLink({ href, label }: { href?: string | null; label: string }) {
  if (!href || !isNavigableUrl(href)) {
    return <span>{label}</span>;
  }
  return (
    <a className="work-detail__external-link" href={href} target="_blank" rel="noreferrer">
      {label}
    </a>
  );
}

function isNavigableUrl(value: string): boolean {
  return isHttpUrl(value) || value.startsWith("/chat?");
}
