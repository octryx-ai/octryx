import { useEffect, useMemo, useState } from "react";

import { text, useLocale } from "../../i18n/index";
import { LoadingState } from "../../layout/LoadingState";
import { readJson } from "../../features/api/chatApiClient";
import {
  barSegments,
  chooseEpic,
  epicProgressPath,
  epicsOf,
  readEpicProgress,
  type EpicProgress,
  type EpicProgressRow,
  type EpicProgressSummary,
} from "./epicViewModel";
import { useCanManageWork } from "./workAccess";
import { newChatHref } from "./workNewChatLink";
import { loadWorkItem } from "./workPlanListApi";
import { OutcomeFacts } from "./WorkOutcome";
import { WorkEpicsStories } from "./WorkEpicsStories";
import { epicNeedsYouText, epicNextStep, epicProblemText, laneText, storiesText } from "./workEpicsText";
import { WorkListRefresh } from "./WorkListRefresh";
import type { WorkItem } from "./workItemTypes";

type WorkEpicsPageProps = {
  items: WorkItem[];
  reloadKey?: string | number;
  onOpenItem: (item: WorkItem) => void;
  workspaceId?: string | null;
  onOpenIntake?: () => void;
};

const EPIC_PARAM = "epic";

function addressedEpic(): string | null {
  return typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get(EPIC_PARAM);
}

function writeEpic(key: string) {
  if (typeof window === "undefined" || !window.location.href) return;
  const next = new URL(window.location.href);
  next.searchParams.set(EPIC_PARAM, key);
  if (next.toString() !== window.location.href) window.history.replaceState(window.history.state, "", next.toString());
}

// Reads the epic's recorded progress. A reload of the same epic keeps its stories on screen; another epic starts empty.
function useEpicProgress(epicId: string, reloadKey: string | number | undefined) {
  const [loaded, setLoaded] = useState<{ epicId: string; progress: EpicProgress } | null>(null);
  // `message` is the server's own text, or "" when it gave none.
  const [failure, setFailure] = useState<{ message: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!epicId) return undefined;
    let cancelled = false;
    setFailure(null);
    setBusy(true);
    readJson<unknown>(epicProgressPath(epicId))
      .then((payload) => { if (!cancelled) setLoaded({ epicId, progress: readEpicProgress(payload) }); })
      .catch((reason: unknown) => {
        if (!cancelled) setFailure({ message: reason instanceof Error ? reason.message : "" });
      })
      .finally(() => { if (!cancelled) setBusy(false); });
    return () => {
      cancelled = true;
    };
  }, [epicId, reloadKey, attempt]);

  const progress = loaded?.epicId === epicId ? loaded.progress : null;
  return { progress, failure, busy, retry: () => setAttempt((value) => value + 1) };
}

// Work › Epics: the selected Epic's lanes as the backend derives them from recorded events.
export function WorkEpicsPage({ items, reloadKey, onOpenItem, workspaceId, onOpenIntake }: WorkEpicsPageProps) {
  const locale = useLocale();
  const epics = useMemo(() => epicsOf(items), [items]);
  const [wanted, setWanted] = useState<string | null>(addressedEpic);
  const epic = chooseEpic(epics, wanted);
  const { progress, failure, busy, retry } = useEpicProgress(epic?.id ?? "", reloadKey);
  const [failedRowId, setFailedRowId] = useState<string | null>(null);

  useEffect(() => {
    if (epic?.source_key) writeEpic(epic.source_key);
  }, [epic?.source_key]);

  const openRow = (row: EpicProgressRow) => {
    setFailedRowId(null);
    const known = items.find((item) => item.id === row.id);
    if (known) onOpenItem(known);
    else void loadWorkItem(row.id).then(onOpenItem).catch(() => setFailedRowId(row.id));
  };

  if (!epic) return <NoEpics workspaceId={workspaceId} onOpenIntake={onOpenIntake} />;

  return (
    <div className="work-epics" data-testid="work-epics">
      <section className="work-epics__epic" aria-label="Epic">
        <EpicHead epic={epic} epics={epics} progress={progress} busy={busy} onSwitch={setWanted} onRefresh={retry} />
        {progress ? <EpicBar summary={progress.summary} /> : null}
        {progress ? <EpicNextStepLine progress={progress} onOpen={openRow} /> : null}
        {progress?.outcome ? (
          <>
            <span className="work-epics__eyebrow">{text(locale, "Outcome", "Ergebnis")}</span>
            <OutcomeFacts outcome={progress.outcome} label={text(locale, "Epic outcome", "Ergebnis des Epics")} />
          </>
        ) : null}
      </section>

      {failure ? <EpicProblem message={failure.message} stale={Boolean(progress)} onRetry={retry} /> : null}
      {!progress ? (
        failure ? null : <LoadingState label={text(locale, "epic", "Epic")}rows={5} onRetry={retry} />
      ) : progress.stories.length === 0 ? (
        <p className="work-epics__note">{text(locale, "This epic has no stories yet.", "Dieses Epic hat noch keine Storys.")}</p>
      ) : (
        <WorkEpicsStories stories={progress.stories} failedRowId={failedRowId} onOpen={openRow} />
      )}

      <p className="work-epics__note">
        {text(locale,
          "Observed, not planned: the platform sets the lanes from recorded events (runs, pull requests, checks, merges), never from what the model says. What is intended is in each item's Change Plan.",
          "Beobachtet, nicht geplant: Die Plattform bestimmt den Stand aus erfassten Ereignissen (Läufe, Pull Requests, Prüfläufe, Merges), nie aus Aussagen des Modells. Was vorgesehen ist, steht im Änderungsplan des jeweiligen Vorgangs.")}
      </p>
    </div>
  );
}

// An epic is created by the agent in a chat, or imported through Intake, which only a Work manager may open.
function NoEpics({ workspaceId, onOpenIntake }: Pick<WorkEpicsPageProps, "workspaceId" | "onOpenIntake">) {
  const locale = useLocale();
  const canManage = useCanManageWork();
  return (
    <div className="work-empty" data-testid="work-epics-empty">
      <div className="work-empty__eyebrow">Epics</div>
      <h2>{text(locale, "No epics yet", "Noch keine Epics")}</h2>
      <p>
        {text(locale, "An epic and its stories show here once they are created here or imported.",
          "Ein Epic und seine Storys erscheinen hier, sobald sie hier erstellt oder importiert wurden.")}
      </p>
      <div className="work-empty__actions">
        <a className="work-area__button work-area__button--primary" href={newChatHref(workspaceId)}>
          {text(locale, "Create an epic in chat", "Epic im Chat erstellen")}
        </a>
        {canManage && onOpenIntake ? (
          <button type="button" className="work-area__button" onClick={onOpenIntake}>
            {text(locale, "Import through Intake", "Über den Eingang importieren")}
          </button>
        ) : null}
      </div>
    </div>
  );
}

function EpicHead({ epic, epics, progress, busy, onSwitch, onRefresh }: {
  epic: WorkItem; epics: WorkItem[]; progress: EpicProgress | null; busy: boolean;
  onSwitch: (key: string) => void; onRefresh: () => void;
}) {
  const locale = useLocale();
  const sourceUrl = progress?.epic.url || epic.source_url;
  return (
    <div className="work-epics__epic-head">
      <span className="work-epics__epic-title">
        <span className="work-epics__eyebrow">
          Epic
          {sourceUrl ? (
            <> · <a href={sourceUrl} target="_blank" rel="noreferrer">{text(locale, "Open the source", "Quelle öffnen")}</a></>
          ) : null}
        </span>
        <span className="work-epics__epic-name">{epic.source_key} · {progress?.epic.title || epic.title}</span>
      </span>
      {epics.length > 1 ? (
        <select className="admin-panel__input work-epics__switch" aria-label={text(locale, "Switch epic", "Epic wechseln")}
          value={epic.source_key} onChange={(event) => onSwitch(event.target.value)}>
          {epics.map((entry) => <option key={entry.id} value={entry.source_key}>{entry.source_key} · {entry.title}</option>)}
        </select>
      ) : null}
      <WorkListRefresh label={text(locale, "Refresh epic", "Epic aktualisieren")} busy={busy} onRefresh={onRefresh} />
    </div>
  );
}

// `stale`: an earlier read's stories are still on screen below.
function EpicProblem({ message, stale, onRetry }: { message: string; stale: boolean; onRetry: () => void }) {
  const locale = useLocale();
  return (
    <div className="work-area__error work-epics__error" role="alert">
      <span>
        {epicProblemText(locale, message)}
        {stale ? ` ${text(locale, "The stories below may be out of date.", "Die Storys unten sind möglicherweise veraltet.")}` : ""}
      </span>
      <button type="button" className="work-area__button" onClick={onRetry}>{text(locale, "Try again", "Erneut versuchen")}</button>
    </div>
  );
}

function EpicBar({ summary }: { summary: EpicProgressSummary }) {
  const locale = useLocale();
  const segments = barSegments(summary).map((segment) => ({ ...segment, label: laneText(locale, segment.lane) }));
  const needsYou = epicNeedsYouText(locale, summary);
  return (
    <div className="work-epics__progress" data-testid="work-epics-counts">
      <span className="work-epics__lanes" role="img" aria-label={segments.map((s) => `${s.count} ${s.label}`).join(", ")}>
        {segments.map((s) => <span key={s.lane} className={`work-epics__lane work-epics__lane--${s.lane}`} style={{ width: `${s.share}%` }} />)}
      </span>
      <span className="work-epics__counts">
        {segments.map((s) => (
          <span key={s.lane}><i className={`work-epics__key work-epics__lane--${s.lane}`} aria-hidden="true" /><strong>{s.count}</strong> {s.label}</span>
        ))}
        <span>{storiesText(locale, summary.total)}</span>
        {needsYou ? <span><strong className="work-epics__count--attention">{needsYou}</strong></span> : null}
      </span>
    </div>
  );
}

function EpicNextStepLine({ progress, onOpen }: { progress: EpicProgress; onOpen: (row: EpicProgressRow) => void }) {
  const locale = useLocale();
  const step = epicNextStep(progress);
  if (!step) return null;
  if (step.kind === "all_done") {
    return <p className="work-epics__next" data-testid="work-epics-next">{text(locale, "Every story is done.", "Alle Storys sind erledigt.")}</p>;
  }
  return (
    <p className="work-epics__next" data-testid="work-epics-next">
      <span>
        {step.kind === "needs_you" ? text(locale, "Next, waiting for you:", "Als Nächstes, wartet auf Sie:")
          : text(locale, "Next, checks failed:", "Als Nächstes, Prüfläufe fehlgeschlagen:")}
      </span>
      <button type="button" className="work-link" onClick={() => onOpen(step.row)}>{step.row.key} · {step.row.title}</button>
    </p>
  );
}
