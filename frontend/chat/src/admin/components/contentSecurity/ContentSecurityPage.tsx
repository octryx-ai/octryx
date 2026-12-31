import { rowHasGap } from "./coverageGapModel";
import { useCallback, useEffect, useState, type CSSProperties } from "react";

import { text as t, useLocale, type Locale } from "../../../i18n/index";
import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import { readJson } from "../../../features/format/adminPanelHelpers";
import { AdminDetectors } from "../policyEngine/AdminDetectors";
import { LevelTag, SubTabs } from "../../../features/settingsKit/SettingsKit";
import "../../../features/settingsKit/settingsKit.css";
import { CoverageFilter, CoverageGapsPanel, CoverageModeWarning } from "./CoverageGaps";
import type { ContentSecurity } from "./contentSecurityModel";
import { readContentSecurity } from "./contentSecurityModel";
import { categoryText, outcomeText, placeSubText, placeText, platformPolicyText } from "./contentSecurityText";

const PATH = "/api/v1/admin/content-security";
type Tab = "overview" | "detectors" | "models";
type Problem = "forbidden" | "failed";

const tabs = (locale: Locale): { id: Tab; label: string }[] => [
  { id: "overview", label: t(locale, "Overview", "Übersicht") }, { id: "detectors", label: t(locale, "Detectors", "Detektoren") },
  { id: "models", label: t(locale, "Approved models", "Freigegebene Modelle") },
];
const legend = (locale: Locale): [string, string][] => [
  ["refuse", t(locale, "Refuse", "Ablehnen")], ["mask", t(locale, "Mask / reroute", "Maskieren / umleiten")],
  ["report", t(locale, "Allow (recorded)", "Erlauben (protokolliert)")], ["none", t(locale, "Not scanned", "Nicht geprüft")],
];
const problemText = (problem: Problem, locale: Locale) => (problem === "forbidden"
  ? t(locale, "Only platform admins can see content security.", "Nur Plattform-Admins können den Inhaltsschutz sehen.")
  : t(locale, "Content security could not be loaded.", "Der Inhaltsschutz konnte nicht geladen werden."));

// Settings → Security → "Content security": what is detected, what is decided, what happens —
// the coverage per surface and category, the one detector library (edited here, stored in the policy set) and the
// approved models (read-only).
export function ContentSecurityPage() {
  const locale = useLocale();
  const { openAdminTab } = useAdminNavigation();
  const [data, setData] = useState<ContentSecurity | null>(null);
  const [workspaces, setWorkspaces] = useState<{ id: string; name: string }[]>([]);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [tab, setTab] = useState<Tab>("overview");
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  const load = useCallback(() => loadOverview(setData, setProblem), []);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    if (tab !== "detectors") return;
    readJson<{ workspaces?: { id: string; name: string }[] }>("/api/v1/admin/policy-engine/entities")
      .then((answer) => setWorkspaces(Array.isArray(answer?.workspaces) ? answer.workspaces : []))
      .catch(() => setWorkspaces([]));
  }, [tab]);

  if (problem) return <p className="sk-err" role="alert">{problemText(problem, locale)}</p>;
  if (!data) return <p className="sk-hint" role="status">{t(locale, "Loading content security…", "Inhaltsschutz wird geladen…")}</p>;

  return (
    <div className="sk-page" data-testid="content-security">
      <SubTabs value={tab} tabs={tabs(locale)} onChange={setTab} label={t(locale, "Content security", "Inhaltsschutz")} />
      {message ? <p className={message.ok ? "admin-panel__success" : "sk-err"} role={message.ok ? "status" : "alert"}>{message.text}</p> : null}
      {tab === "overview" ? <OverviewTab data={data} onTab={setTab} onOpenPolicies={() => openAdminTab("cedarPolicies")} /> : null}
      {tab === "detectors" ? (
        <AdminDetectors target={data.editTarget} workspaces={workspaces}
          onSaved={async (text) => { await load(); setMessage({ ok: true, text }); }} />
      ) : null}
      {tab === "models" ? <ModelsTab data={data} /> : null}
    </div>
  );
}

type SetState<T> = (value: T) => void;

async function loadOverview(setData: SetState<ContentSecurity | null>, setProblem: SetState<Problem | null>) {
  try {
    setData(readContentSecurity(await readJson<unknown>(PATH)));
  } catch (error) {
    setProblem((error as { status?: number }).status === 403 ? "forbidden" : "failed");
  }
}

// What is detected, what is decided and what happens then, each with the place where it is changed.
function Pipeline({ data, onTab, onOpenPolicies }: { data: ContentSecurity; onTab: (tab: Tab) => void; onOpenPolicies: () => void }) {
  const locale = useLocale();
  const coverage = data.coverage;
  return (
    <div className="sk-pipe">
      <section className="admin-panel__card">
        <span className="sk-pipe__n">{t(locale, "1 · Detect", "1 · Erkennen")}</span>
        <h2>{coverage.detectors}{t(locale, " detectors", coverage.detectors === 1 ? " Detektor" : " Detektoren")}</h2>
        <p className="sk-hint">{coverage.customDetectors}{t(locale, " custom.", " davon eigene.")}</p>
        <button type="button" className="sk-link" onClick={() => onTab("detectors")}>{t(locale, "Detectors", "Detektoren")}</button>
      </section>
      <section className="admin-panel__card">
        <span className="sk-pipe__n">{t(locale, "2 · Decide", "2 · Entscheiden")}</span>
        <h2>{coverage.contentPolicies}{t(locale, " content ", " ")}{coverage.contentPolicies === 1
          ? t(locale, "policy", "Inhaltsrichtlinie") : t(locale, "policies", "Inhaltsrichtlinien")}</h2>
        <p className="sk-hint">
          {coverage.publishedVersion
            ? t(locale, `Published in Policies, version ${coverage.publishedVersion}.`, `In den Richtlinien veröffentlicht, Version ${coverage.publishedVersion}.`)
            : t(locale, "No policy set is published yet.", "Noch kein Richtliniensatz veröffentlicht.")}{" "}
          {t(locale, "Each says block, mask or reroute per category.", "Jede legt je Kategorie fest: blockieren, maskieren oder umleiten.")}
        </p>
        <p className="sk-hint" data-testid="content-platform-policies">
          {t(locale, "Always enforced on every model call, every driver: ", "Immer durchgesetzt, bei jedem Modellaufruf und jedem Treiber: ")}{coverage.platformPolicies.map((item) => platformPolicyText(item, locale)).join(" · ") || t(locale, "none", "keine")}.
        </p>
        <button type="button" className="sk-link" onClick={onOpenPolicies}>{t(locale, "Open Policies", "Richtlinien öffnen")}</button>
      </section>
      <section className="admin-panel__card">
        <span className="sk-pipe__n">{t(locale, "3 · Act", "3 · Handeln")}</span>
        <h2>{data.approvedModels.filter((model) => model.approvedFor.length).length}{t(locale, " approved models", " freigegebene Modelle")}</h2>
        <p className="sk-hint">{t(locale, "Reroute targets for sensitive data. Classification limits which levels may use them.",
          "Umleitungsziele für sensible Daten. Die Klassifizierung begrenzt, welche Stufen sie nutzen dürfen.")}</p>
        <button type="button" className="sk-link" onClick={() => onTab("models")}>{t(locale, "Approved models", "Freigegebene Modelle")}</button>
      </section>
    </div>
  );
}

function OverviewTab({ data, onTab, onOpenPolicies }: { data: ContentSecurity; onTab: (tab: Tab) => void; onOpenPolicies: () => void }) {
  const locale = useLocale();
  const coverage = data.coverage;
  const [onlyGaps, setOnlyGaps] = useState(false);
  const [reviewing, setReviewing] = useState(false);
  const mode = coverage.mode === "off" ? t(locale, "off", "aus") : t(locale, "in shadow", "im Schattenmodus");
  return (
    <>
      <Pipeline data={data} onTab={onTab} onOpenPolicies={onOpenPolicies} />
      <section className="admin-panel__card" aria-label={t(locale, "Coverage", "Abdeckung")}>
        <div className="admin-panel__section-header">
          <span>{t(locale, "Coverage — what happens where", "Abdeckung — was wo geschieht")}</span>
          <span className="sk-muted">{t(locale, "from the published policies", "aus den veröffentlichten Richtlinien")}{coverage.mode !== "enforce"
            ? t(locale, ` · the policy engine is ${mode}`, ` · Richtlinien-Engine ${mode}`) : ""}</span>
        </div>
        <CoverageModeWarning mode={coverage.mode} onOpenPolicies={onOpenPolicies} />
        <CoverageFilter rows={coverage.rows} onlyGaps={onlyGaps} onOnlyGaps={setOnlyGaps} onReview={() => setReviewing(true)} />
        <CoverageGrid coverage={coverage} onlyGaps={onlyGaps} />
        <div className="sk-chips">{legend(locale).map(([tone, label]) => <span key={tone} className={`sk-out sk-out--${tone}`}>{label}</span>)}</div>
      </section>
      {reviewing ? (
        <CoverageGapsPanel coverage={coverage} onClose={() => setReviewing(false)} onDetectors={() => onTab("detectors")} onOpenPolicies={onOpenPolicies} />
      ) : null}
    </>
  );
}

// What happens per surface (rows) and category (columns); optionally only the rows with a gap.
function CoverageGrid({ coverage, onlyGaps }: { coverage: ContentSecurity["coverage"]; onlyGaps: boolean }) {
  const locale = useLocale();
  return (
    <div className="sk-cov" data-testid="content-coverage" style={{ "--sk-cov-columns": coverage.categories.length } as CSSProperties}>
      <div className="h">{t(locale, "Where", "Wo")}</div>
      {coverage.categories.map((category) => <div key={category.id} className="h">{categoryText(category.id, category.label, locale)}</div>)}
      {coverage.rows.filter((row) => !onlyGaps || rowHasGap(row)).map((row) => (
        <div key={row.key} className="sk-cov__row">
          <div className="s">{placeText(row, locale)}<small>{placeSubText(row, locale)}</small></div>
          {row.cells.map((cell) => (
            <div key={cell.category} data-cat={categoryText(cell.category, cell.category, locale)}>
              <span className={`sk-out sk-out--${cell.tone}`}>{outcomeText(cell, locale)}</span>
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}

function ModelsTab({ data }: { data: ContentSecurity }) {
  const locale = useLocale();
  const levelOf = (key: string) => data.levels.find((level) => level.key === key);
  const model = t(locale, "Model", "Modell");
  const clearedUpTo = t(locale, "Cleared up to", "Freigegeben bis");
  const approvedFor = t(locale, "Approved for", "Freigegeben für");
  return (
    <div className="sk-page">
      <table className="admin-panel__table sk-cards" data-testid="content-models">
        <thead><tr><th>{model}</th><th>{clearedUpTo}</th><th>{approvedFor}</th><th>{t(locale, "Levels that may use it", "Stufen, die es nutzen dürfen")}</th></tr></thead>
        <tbody>
          {data.approvedModels.length === 0 ? <tr><td colSpan={4} className="admin-panel__cell--muted">{t(locale, "No company-gateway model.", "Kein Modell des Unternehmens-Gateways.")}</td></tr> : null}
          {data.approvedModels.map((row) => {
            const cleared = levelOf(row.clearedUpTo);
            return (
              <tr key={row.alias}>
                <td data-label={model}><div className="sk-name">{row.alias}</div><div className="sk-sub">{t(locale, "Company gateway", "Unternehmens-Gateway")}</div></td>
                <td data-label={clearedUpTo}>{cleared ? <LevelTag label={cleared.label} color={cleared.color} /> : row.clearedUpTo}</td>
                <td data-label={approvedFor}>
                  {row.approvedFor.length ? <span className="sk-chips">{row.approvedFor.map((item) => <span key={item} className="admin-policy-chip">{categoryText(item, item, locale)}</span>)}</span>
                    : <span className="admin-panel__cell--muted">–</span>}
                </td>
                <td data-label={t(locale, "Levels", "Stufen")}>{row.levels.map((key) => levelOf(key)?.label ?? key).join(", ") || "–"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
