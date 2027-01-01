import { useEffect, useState } from "react";
import type { ReactNode } from "react";

import { SettingsDrawer } from "../../../features/projectsTab/SettingsDrawer";
import { CedarCode } from "./CedarCode";
import { PolicySentence } from "../../../features/policyEngine/PolicySentence";
import { loadPolicy, loadPolicyDenialCounts } from "./policyEngineApi";
import { text as t, useLocale } from "../../../i18n/index";
import { policyText } from "../../../features/policyEngine/policyGerman";
import { stateName } from "../../../features/policyEngine/policyEngineStatus";
import type { TestReport } from "../../../features/policyEngine/policyEngineVersions";
import { effectOf, policyStatus, readPolicyHistory, sourceName } from "../../../features/policyEngine/policyCatalogModel";
import type { PolicyHistoryEntry, PolicyItem } from "../../../features/policyEngine/policyCatalogModel";
import type { MenuEntry } from "./PolicyList";
import { formatDateTime } from "../../../features/format/dateTime";


export type DrawerContext = {
  versionNumber: number | null;
  versionState: string | null;
  publishedVersion: number | null;
  testReport: TestReport | null;
  // Engine mode: in shadow mode a Cedar deny did not block anything, so the effect says "would have denied".
  engineMode?: string;
};

type PolicyDrawerProps = {
  item: PolicyItem;
  context: DrawerContext;
  actions: { primary: MenuEntry | null; secondary: MenuEntry[]; danger: MenuEntry | null };
  onShowDecisions: () => void;
  onEditSource: (() => void) | null;
  onClose: () => void;
  confirmRemove?: boolean;
  /** "What would it block?" for builder policies. */
  impact?: ReactNode;
  /** Named connections by name, with a link back to the connector cards. */
  connectionLabel?: (id: string) => string;
  onOpenConnectors?: (() => void) | null;
  /** What this draft policy would have blocked in live traffic (draft shadow). */
  draftTraffic?: ReactNode;
};

// One policy: the sentence, the details, its effect in the decision log, the saved test cases
// that reference it, its version history and its Cedar (read-only, collapsed). Generated baseline policies are
// shown read-only with where they are edited.
export function PolicyDrawer({ item, context, actions, onShowDecisions, onEditSource, onClose, confirmRemove = false, impact = null,
  connectionLabel = (id) => id, onOpenConnectors = null, draftTraffic = null }: PolicyDrawerProps) {
  const locale = useLocale();
  const generated = item.change === null;
  const status = policyStatus(item, context.versionState, locale);
  const [history, setHistory] = useState<PolicyHistoryEntry[] | null>(null);
  const [blocked, setBlocked] = useState<number | null>(null);

  useEffect(() => {
    let alive = true;
    const version = item.change === "removed" ? context.publishedVersion : context.versionNumber;
    if (!generated && version !== null) {
      void loadPolicy(version, item.id).then((raw) => { if (alive) setHistory(readPolicyHistory(raw)); }).catch(() => { if (alive) setHistory([]); });
    }
    if (!generated && item.change !== "new") {
      void loadPolicyDenialCounts()
        .then((raw) => {
          const denied = (raw as { denied?: Record<string, number> } | null)?.denied ?? {};
          if (alive) setBlocked(Number(denied[item.id] ?? 0));
        })
        .catch(() => { if (alive) setBlocked(null); });
    }
    return () => { alive = false; };
  }, [item.id, item.change, generated, context.versionNumber, context.publishedVersion]);

  const footer = <DrawerFooter generated={generated} actions={actions} onClose={onClose} onEditSource={onEditSource} />;

  return (
    <SettingsDrawer eyebrow={`${t(locale, "Policy", "Richtlinie")} · ${sourceName(item.source, locale)}`} title={item.name} size="detail" onClose={onClose} footer={footer}>
      <div className="policies__row" data-testid="policy-drawer">
        <span className={`work-badge work-badge--${effectOf(item).tone}`}>{effectOf(item, locale).label}</span>
        <span className={`work-badge work-badge--${status.tone}`}>{status.label}</span>
        <span className="admin-policy-inline-code">{item.id}</span>
      </div>
      {confirmRemove ? (
        <div className="policies__warn" data-testid="policy-drawer-confirm-remove">
          {t(locale, "Remove this policy from the draft? It stops blocking once the draft is published, which goes through review like every change. Press ",
            "Diese Richtlinie aus dem Entwurf entfernen? Sie sperrt nicht mehr, sobald der Entwurf veröffentlicht ist; er wird wie jede Änderung geprüft. Wählen Sie ")}<b>{t(locale, "Confirm remove", "Entfernen bestätigen")}</b>.
        </div>
      ) : null}
      <section className="work-detail__section">
        <h3>{t(locale, "In plain language", "In einfachen Worten")}</h3>
        <PolicySentence segments={item.sentence} testId="policy-drawer-sentence" />
        {item.description ? <p>{item.description}</p> : null}
        {item.warnings.map((warning) => <div key={`${warning.code}-${warning.id}`} className="policies__warn" data-testid="policy-drawer-warning">{warning.message}</div>)}
      </section>
      <DetailsSection item={item} generated={generated} connectionLabel={connectionLabel} onOpenConnectors={onOpenConnectors} />
      {!generated ? (
        <EffectSection item={item} blocked={blocked} engineMode={context.engineMode} testReport={context.testReport}
          draftTraffic={draftTraffic} onShowDecisions={onShowDecisions} />
      ) : null}
      {impact ? <section className="work-detail__section">{impact}</section> : null}
      {!generated ? <HistorySection history={history} /> : null}
      <details className="policies__advanced">
        <summary>Cedar</summary>
        <CedarCode text={item.text} testId="policy-drawer-cedar" />
      </details>
    </SettingsDrawer>
  );
}

function DrawerFooter({ generated, actions, onClose, onEditSource }: {
  generated: boolean;
  actions: { primary: MenuEntry | null; secondary: MenuEntry[]; danger: MenuEntry | null };
  onClose: () => void;
  onEditSource: (() => void) | null;
}) {
  const locale = useLocale();
  return generated ? (
    <>
      <span className="policies__spacer" />
      <button type="button" className="admin-panel__action-btn" onClick={onClose}>{t(locale, "Close", "Schliessen")}</button>
      {onEditSource ? <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="policy-edit-source" onClick={onEditSource}>{t(locale, "Edit at the source", "An der Quelle bearbeiten")}</button> : null}
    </>
  ) : (
    <>
      {actions.danger ? <button type="button" className="admin-panel__action-btn admin-panel__action-btn--danger" data-testid="policy-drawer-remove" disabled={actions.danger.disabled} onClick={actions.danger.onSelect}>{actions.danger.label}</button> : null}
      <span className="policies__spacer" />
      {actions.secondary.map((entry) => (
        <button key={entry.label} type="button" className="admin-panel__action-btn" disabled={entry.disabled} onClick={entry.onSelect}>{entry.label}</button>
      ))}
      {actions.primary ? <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="policy-drawer-edit" disabled={actions.primary.disabled} onClick={actions.primary.onSelect}>{actions.primary.label}</button> : null}
    </>
  );
}

function DetailsSection({ item, generated, connectionLabel, onOpenConnectors }: {
  item: PolicyItem;
  generated: boolean;
  connectionLabel: (id: string) => string;
  onOpenConnectors: (() => void) | null;
}) {
  const locale = useLocale();
  const origin = generated ? `${sourceName(item.source, locale)} ${t(locale, "(generated, read-only)", "(generiert, schreibgeschützt)")}`
    : item.source === "builder" ? t(locale, "Builder (re-opens in the builder)", "Editor (öffnet sich wieder im Editor)")
      : t(locale, "Hand-written Cedar — edit it in the Cedar editor", "Handgeschriebener Cedar-Code – im Cedar-Editor bearbeiten");
  return (
    <section className="work-detail__section">
      <h3>Details</h3>
      <div className="work-detail__kv-grid">
        <dl className="work-detail__kv"><dt>{t(locale, "Scope", "Bereich")}</dt><dd>{item.scope}</dd></dl>
        <dl className="work-detail__kv"><dt>{t(locale, "Enforced at", "Durchgesetzt bei")}</dt><dd>{item.points.join(", ") || "—"}</dd></dl>
        <dl className="work-detail__kv"><dt>{t(locale, "Author", "Autor")}</dt><dd>{item.lastChanged ? `${item.lastChanged.byName || item.lastChanged.by || "—"} · v${item.lastChanged.version}` : "—"}</dd></dl>
        {item.references.connections.length ? (
          <dl className="work-detail__kv" data-testid="policy-drawer-connections"><dt>{t(locale, "Connections", "Verbindungen")}</dt>
            <dd>{item.references.connections.map(connectionLabel).join(", ")}
              {onOpenConnectors ? <> · <button type="button" className="policies__link" data-testid="policy-drawer-open-connectors" onClick={onOpenConnectors}>{t(locale, "Open connectors", "Konnektoren öffnen")}</button></> : null}</dd></dl>
        ) : null}
        <dl className="work-detail__kv"><dt>{t(locale, "Source", "Quelle")}</dt><dd>{origin}</dd></dl>
      </div>
      {generated ? <p data-testid="policy-drawer-generated">{t(locale, "Generated from the ", "Generiert aus: ")}{sourceName(item.source, locale)}{t(locale, ". Read-only here", ". Hier schreibgeschützt")}{item.editWhere ? t(locale, ` — edit it at ${item.editWhere}`, ` – bearbeiten unter ${item.editWhere}`) : ""}.</p> : null}
    </section>
  );
}

function EffectSection({ item, blocked, engineMode, testReport, draftTraffic, onShowDecisions }: {
  item: PolicyItem;
  blocked: number | null;
  engineMode?: string;
  testReport: TestReport | null;
  draftTraffic: ReactNode;
  onShowDecisions: () => void;
}) {
  const locale = useLocale();
  const cases = (testReport?.results ?? []).filter((result) => result.determining.includes(item.id));
  const failing = cases.filter((result) => !result.passed);
  return (
    <section className="work-detail__section">
      <h3>{t(locale, "Effect", "Wirkung")}</h3>
      <p data-testid="policy-drawer-effect">
        {item.change === "new" ? <>{t(locale, "Not published yet — check ", "Noch nicht veröffentlicht – prüfen Sie ")}<b>{t(locale, "What would this block?", "Was würde sie sperren?")}</b>{t(locale, " in the editor.", " im Editor.")}</>
          : blocked === null ? t(locale, "Decisions are loading…", "Entscheidungen werden geladen…")
            : <>{engineMode === "enforce" ? t(locale, "Denied", "Verweigert:") : t(locale, "Would have denied", "Wäre verweigert worden:")} <b>{blocked}</b>
              {blocked === 1 ? t(locale, " request", " Anfrage") : t(locale, " requests", " Anfragen")}{t(locale, " in the last 7 days. ", " in den letzten 7 Tagen. ")}
              <button type="button" className="policies__link" data-testid="policy-drawer-decisions" onClick={onShowDecisions}>{t(locale, "Show in Decisions", "In Entscheidungen anzeigen")}</button></>}
      </p>
      {draftTraffic}
      <p data-testid="policy-drawer-cases">
        {cases.length ? <>{t(locale, "Test cases: ", "Testfälle: ")}<b>{cases.length}</b>{t(locale, " reference this policy · ", " mit Bezug auf diese Richtlinie · ")}
          {failing.length ? <span className="policies__fail">{failing.length} {t(locale, "fail", "fehlgeschlagen")}</span> : t(locale, "all pass", "alle bestanden")}.</>
          : t(locale, "No saved test case references this policy yet.", "Noch kein gespeicherter Testfall bezieht sich auf diese Richtlinie.")}
      </p>
    </section>
  );
}

function HistorySection({ history }: { history: PolicyHistoryEntry[] | null }) {
  const locale = useLocale();
  return (
    <section className="work-detail__section">
      <h3>{t(locale, "History", "Verlauf")}</h3>
      {history === null ? <p>{t(locale, "Loading…", "Wird geladen…")}</p> : history.length ? (
        <ul className="policies__summary" data-testid="policy-drawer-history">
          {history.map((entry) => (
            <li key={entry.version}>v{entry.version} · {policyText(locale, entry.change)} · {stateName(entry.state, locale)}{entry.byName ? ` · ${t(locale, "by", "von")} ${entry.byName}` : ""}{entry.publishedAt ? ` · ${t(locale, "published", "veröffentlicht")} ${formatDateTime(entry.publishedAt)}` : ""}</li>
          ))}
        </ul>
      ) : <p>{t(locale, "No history yet.", "Noch kein Verlauf.")}</p>}
    </section>
  );
}
