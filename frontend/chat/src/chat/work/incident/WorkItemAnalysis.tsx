import { incidentPack } from "../../../providers/workSources";
import { useCallback, useEffect, useState } from "react";

import { hasConnector } from "../../../features/connectors/connectorPresence";
import { useInstalledConnectors } from "../../../features/connectors/installedConnectors";
import { InstalledConnectorsNotice } from "../../../features/connectors/InstalledConnectorsNotice";
import { text, useLocale, type Locale } from "../../../i18n/index";
import { itemTime } from "../WorkItemDetailText";
import { useCanManageWork } from "../workAccess";
import type { WorkItem } from "../workItemTypes";
import { PlainText } from "../WorkSourceParts";
import { AnalysisBody } from "./AnalysisBody";
import { AnalysisSeatCommand } from "./AnalysisSeatCommand";
import { ReporterQuestions } from "./ReporterQuestions";
import { loadAnalysis, loadAnalysisSettings, startAnalysis } from "./incidentApi";
import {
  ANALYSIS_POLL_MS,
  NO_ANALYSIS,
  analysisCauseText,
  analysisInProgress,
  analysisLoadErrorText,
  analysisRunnerText,
  analysisStateText,
  analyzeRefusalText,
  latestAnalysisNote,
  readAnalysisView,
  readWorknotePreview,
  seatCommandToShow,
  worknoteRefusalText,
} from "./incidentAnalysisModel";
import { readAnalysisSettings } from "./incidentSettingsModel";
import type { AnalysisView } from "./incidentAnalysisModel";
import { providerWork } from "../../providers/installedWork";
import type { Worknote, WorknoteProvider } from "../../providers/workTypes";
import "./incident.css";

// Kept as wording functions, so a message on screen follows a language change.
type Say = (locale: Locale) => string;
type Message = { ok: boolean; say: Say };

// The incident analysis of a Work Item (D): start it, follow its state, read it with its citations. The analysis
// is agent-written data and never changes the item. source items offer "Send as work note": the server's preview
// (nothing sent) decides whether it is available; it stays disabled with the reason while write-back is off, and
// when it is on the exact text is shown and sent only after an explicit confirmation. A Workspace whose runner is
// `seat` shows the `octryx-claude analyze <KEY>` command instead of the start button (the server never starts it).
// The server answers analyses only to the Work role, so a reader's view asks for none.
export function WorkItemAnalysis({ item, pollMs = ANALYSIS_POLL_MS }: { item: WorkItem; pollMs?: number }) {
  return useCanManageWork() ? <ManagedAnalysis item={item} pollMs={pollMs} /> : <ReaderAnalysis item={item} />;
}

function ReaderAnalysis({ item }: { item: WorkItem }) {
  const locale = useLocale();
  const note = latestAnalysisNote(item);
  if (note) return <AnalysisNote note={note} locale={locale} />;
  return (
    <p className="work-detail__empty" data-testid="analysis-reader">
      {text(locale, "Analyses are shown to people who may manage work.", "Analysen sehen nur Personen, die Arbeit verwalten dürfen.")}
    </p>
  );
}

function AnalysisNote({ note, locale }: { note: NonNullable<ReturnType<typeof latestAnalysisNote>>; locale: Locale }) {
  return (
    <div data-testid="analysis-note">
      <p className="work-detail__empty">
        {text(locale, `Analysis note${note.at ? ` of ${itemTime(locale, note.at)}` : ""} (written by an agent):`,
          `Analysenotiz${note.at ? ` vom ${itemTime(locale, note.at)}` : ""} (von einem Agent verfasst):`)}
      </p>
      <PlainText text={note.text} empty="" />
    </div>
  );
}

function ManagedAnalysis({ item, pollMs }: { item: WorkItem; pollMs: number }) {
  const locale = useLocale();
  const state = useAnalysisState(item);
  const { view, busy, message, worknote, confirming, setConfirming, runner, note } = state;
  // Sending back to the source needs its connector; asked for only where something could be sent.
  const pack = providerWork.find((entry) => entry.key === item.source_type?.trim().toLowerCase());
  const reporter = providerWork.find((entry) => entry.reporter);
  const installed = useInstalledConnectors(Boolean(pack?.worknote || (reporter && view?.analysis?.openQuestions.length)));
  const notes = pack && hasConnector(installed, pack.key) ? pack.worknote : undefined;
  const WorknoteSection = notes?.Section;
  const { running, hasAnalysis } = useAnalysisFollowUps(item, pollMs, state, notes);
  const { start, send } = analysisActions(item, state, notes);

  if (!view) return <p className="work-detail__empty" role="status">{text(locale, "Loading the analysis…", "Analyse wird geladen…")}</p>;

  const tone = view.state === "done" ? "active" : view.state === "none" || view.state === "running" ? "neutral" : "danger";
  const seatCommand = seatCommandToShow(view, runner, item.source_key);
  const cause = analysisCauseText(view, locale);
  const ranIn = analysisRunnerText(view, locale);
  const startLabel = busy && !confirming ? text(locale, "Analysing…", "Wird analysiert…")
    : running ? text(locale, "Analysis running…", "Analyse läuft…")
      : view.state === "done" || note ? text(locale, "Analyse again", "Erneut analysieren") : text(locale, "Start analysis", "Analyse starten");
  return (
    <div className="work-analysis" data-testid="work-analysis">
      <div className="work-analysis__bar">
        {seatCommand ? null : (
          // Secondary: the panel's one primary action is Start workflow in its header (UI set).
          <button type="button" className="work-area__button" disabled={busy || running}
            onClick={() => void start()} data-testid="analysis-start">
            {startLabel}
          </button>
        )}
        <span className={`work-badge work-badge--${tone}`} data-testid="analysis-state" role="status">{analysisStateText(view, locale)}</span>
      </div>
      {cause ? <p className="work-area__error" data-testid="analysis-cause-detail">{cause}</p> : null}
      {seatCommand ? <AnalysisSeatCommand command={seatCommand} /> : null}
      {ranIn ? <p className="work-detail__empty" data-testid="analysis-runner">{ranIn}</p> : null}
      {view.analysis ? (
        <AnalysisBody analysis={view.analysis}>
          <ReporterQuestions key={`${view.id ?? ""}:${view.reporterQuestion?.state ?? ""}`} workItemId={item.id} analysisId={view.id} questions={view.analysis.openQuestions}
            initial={view.reporterQuestion} installed={Boolean(reporter && hasConnector(installed, reporter.key))} />
        </AnalysisBody>
      ) : note ? <AnalysisNote note={note} locale={locale} /> : null}
      {WorknoteSection ? (
        <WorknoteSection item={item} worknote={worknote} busy={busy} hasAnalysis={hasAnalysis} confirming={confirming}
          setConfirming={setConfirming} onSend={() => void send()} locale={locale} />
      ) : null}
      <InstalledConnectorsNotice installed={installed} />
      {message ? (
        <p className={message.ok ? "work-area__notice" : "work-area__error"} role={message.ok ? "status" : "alert"} data-testid="analysis-message">
          {message.say(locale)}
        </p>
      ) : null}
    </div>
  );
}

// The analysis, the page's messages and the work-note preview; the analysis loads again for another item and the
// Workspace's runner once per Workspace.
function useAnalysisState(item: WorkItem) {
  const [view, setView] = useState<AnalysisView | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);
  const [worknote, setWorknote] = useState<Worknote | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [runner, setRunner] = useState<string | null>(null);

  const load = useCallback(async (isCurrent: () => boolean = () => true) => {
    try {
      const read = readAnalysisView(await loadAnalysis(item.id));
      if (isCurrent()) setView(read ?? NO_ANALYSIS);
    } catch (error) {
      if (!isCurrent()) return;
      // 404: no analysis yet (or no read route on this server); the start button still works.
      setView(NO_ANALYSIS);
      if ((error as { status?: number })?.status !== 404) setMessage({ ok: false, say: (locale) => analysisLoadErrorText(error, locale) });
    }
  }, [item.id]);

  useEffect(() => {
    let current = true;
    setView(null);
    setMessage(null);
    setWorknote(null);
    setConfirming(false);
    void load(() => current);
    return () => { current = false; };
  }, [load]);

  // The Workspace's runner, once per Workspace; unreadable settings keep the button (the server still answers
  // `analysis_runs_in_seat` with the command).
  const projectId = item.project_id ?? "";
  useEffect(() => {
    setRunner(null);
    if (!projectId) return undefined;
    let current = true;
    loadAnalysisSettings(projectId)
      .then((payload) => { if (current) setRunner(readAnalysisSettings(payload)?.runner ?? null); })
      .catch(() => { if (current) setRunner(null); });
    return () => { current = false; };
  }, [projectId]);
  const note = latestAnalysisNote(item);
  return { view, setView, busy, setBusy, message, setMessage, worknote, setWorknote, confirming, setConfirming, runner, note, load };
}

type AnalysisState = ReturnType<typeof useAnalysisState>;

const NOT_A_PREVIEW: Say = (locale) =>
  text(locale, "The server's answer was not a work-note preview", "Die Antwort des Servers war keine Vorschau einer Work Note");
const ALREADY_SENT: Say = (locale) => worknoteRefusalText({ code: incidentPack?.incidents?.alreadyPosted ?? "already_posted" }, locale);

function useAnalysisFollowUps(item: WorkItem, pollMs: number, { view, load, note, setWorknote }: AnalysisState, notes?: WorknoteProvider) {
  const running = analysisInProgress(view);
  useEffect(() => {
    if (!running) return undefined;
    let current = true;
    const timer = setInterval(() => { void load(() => current); }, pollMs);
    return () => { current = false; clearInterval(timer); };
  }, [running, load, pollMs]);

  // The work note: asked only for a source item with an analysis; the preview sends nothing.
  const hasAnalysis = Boolean(view?.analysis || note);
  const loaded = view !== null;
  useEffect(() => {
    if (!notes || !hasAnalysis || !loaded) return undefined;
    let current = true;
    notes.preview(item.id, note?.at ?? null)
      .then((payload) => { if (current) setWorknote(readWorknotePreview(payload) ?? { available: false, reason: NOT_A_PREVIEW }); })
      .catch((error) => { if (current) setWorknote({ available: false, reason: (locale) => worknoteRefusalText(error, locale) }); });
    return () => { current = false; };
  }, [notes, hasAnalysis, loaded, item.id, note?.at, view?.finishedAt, setWorknote]);
  return { running, hasAnalysis };
}

function analysisActions(item: WorkItem, { load, note, setView, setBusy, setMessage, setConfirming, setWorknote }: AnalysisState, notes?: WorknoteProvider) {
  const start = async () => {
    setBusy(true);
    setMessage(null);
    try {
      const read = readAnalysisView(await startAnalysis(item.id));
      if (read) setView(read);
      else await load();
    } catch (error) {
      setMessage({ ok: false, say: (locale) => analyzeRefusalText(error, locale) });
    } finally {
      setBusy(false);
    }
  };

  const send = async () => {
    if (!notes) return;
    setBusy(true);
    setMessage(null);
    try {
      await notes.send(item.id, note?.at ?? null);
      setConfirming(false);
      setWorknote({ available: false, reason: ALREADY_SENT });
      setMessage({ ok: true, say: (locale) => text(locale, `Sent the analysis summary to ${item.source_key} as a work note.`,
        `Die Zusammenfassung der Analyse wurde als Work Note an ${item.source_key} gesendet.`) });
    } catch (error) {
      setMessage({ ok: false, say: (locale) => `${text(locale, "Not sent", "Nicht gesendet")}: ${worknoteRefusalText(error, locale)}.` });
    } finally {
      setBusy(false);
    }
  };
  return { start, send };
}
