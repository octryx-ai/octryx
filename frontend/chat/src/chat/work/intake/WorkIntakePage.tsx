import { useEffect, useState } from "react";

import { loadIntakeOverview } from "./workIntakeApi";
import type { IntakeOverview, IntakeSummary } from "../../../features/work/intake/workIntakeTypes";
import { failure as describeFailure, message, say, useFlowText, type Message } from "../flows/flowText";
import { IntakeList } from "./IntakeCards";
import { IntakeGapNotice, IntakeSourcesCard, type WorkIntakeActions } from "./IntakeSources";
import type { IntakeSetupTarget } from "./useIntakeSetup";
import { WorkIntakeSetupDrawer } from "./WorkIntakeSetupDrawer";
import { workflowModeOf } from "../../../features/work/intake/intakeSyncModel";
import { previewIntake } from "../../../features/work/intake/workIntakeSetupApi";
import "../../../features/work/intake/workIntake.css";
import { LoadingState } from "../../../layout/LoadingState";

// What the setup drawer saved: the edited intake, or the one the list did not have before.
type SavedIntake = { workspaceId: string; id: string | null; known: string[] };

const isSaved = (saved: SavedIntake | null, workspaceId: string, intake: IntakeSummary) =>
  saved?.workspaceId === workspaceId && (saved.id ? saved.id === intake.id : !saved.known.includes(intake.id));

// The Workspace's overview. A reload keeps the page on screen; another Workspace starts empty.
function useIntakeOverview(workspaceId: string, reload: string) {
  const [loaded, setLoaded] = useState<{ workspaceId: string; overview: IntakeOverview } | null>(null);
  const [error, setError] = useState<Message | null>(null);
  useEffect(() => {
    let active = true;
    setError(null);
    loadIntakeOverview(workspaceId)
      .then((overview) => active && setLoaded({ workspaceId, overview }))
      .catch((err) => active && setError(describeFailure(err, message("Could not load the intake overview.", "Die Eingänge konnten nicht geladen werden."))));
    return () => {
      active = false;
    };
  }, [workspaceId, reload]);
  return { overview: loaded?.workspaceId === workspaceId ? loaded.overview : null, error };
}

// One preview at a time; its result becomes the page's notice.
function useIntakePreview(workspaceId: string, setNotice: (notice: Message | null) => void, reloadPage: () => void) {
  const [previewingId, setPreviewingId] = useState<string | null>(null);
  const preview = (intake: IntakeSummary) => {
    if (previewingId !== null) return;
    setNotice(null);
    setPreviewingId(intake.id);
    previewIntake(workspaceId, intake.id)
      .then(() => setNotice(message(
        `Preview of "${intake.name}" finished; nothing was written. See its run history.`,
        `Vorschau für „${intake.name}“ abgeschlossen. Nichts wurde geschrieben. Details stehen im Laufverlauf.`)))
      .catch((failure) => setNotice(describeFailure(failure, message("The preview failed.", "Die Vorschau ist fehlgeschlagen."))))
      .finally(() => { setPreviewingId(null); reloadPage(); });
  };
  return { previewingId, preview };
}

// Work → Configure → Intake: which items flow from this Workspace's
// connections into Work. Connections are declared in Workspace → Connectors; an intake only picks from them.
export function WorkIntakePage({ workspaceId, workspaceName, reloadKey, onOpenConnectors }: {
  workspaceId: string;
  workspaceName: string;
  reloadKey?: string | number;
  onOpenConnectors: () => void;
}) {
  const { locale, t } = useFlowText();
  const [setup, setSetup] = useState<IntakeSetupTarget | null>(null);
  const [saved, setSaved] = useState<SavedIntake | null>(null);
  const [notice, setNotice] = useState<Message | null>(null);
  const [localReload, setLocalReload] = useState(0);
  const reload = `${reloadKey ?? ""}:${localReload}`;
  const { overview, error } = useIntakeOverview(workspaceId, reload);
  const reloadPage = () => setLocalReload((value) => value + 1);
  const { previewingId, preview } = useIntakePreview(workspaceId, setNotice, reloadPage);
  const openSetup = (target: IntakeSetupTarget) => { setNotice(null); setSaved(null); setSetup(target); };
  const actions: WorkIntakeActions = {
    onOpenConnectors,
    onSetUp: (sourceKind) => openSetup({ sourceKind }),
    onEdit: (intake) => openSetup({ intakeId: intake.id }),
    onPreview: preview,
  };

  const failure = error ? (
    <div className="work-area__error" role="alert">
      {say(locale, error)} <button type="button" className="work-area__button" onClick={reloadPage}>{t("Try again", "Erneut versuchen")}</button>
    </div>
  ) : null;
  if (!overview) return failure ?? <LoadingState label={t("intake", "Eingang")} variant="page" />;
  // The drawer saves a new intake before its preview, so a closed drawer can leave one that is not listed yet.
  const finishSetup = (target: IntakeSetupTarget, done: boolean) => {
    const id = "intakeId" in target ? target.intakeId : null;
    if (done || !id) setSaved({ workspaceId, id, known: overview.intakes.map((intake) => intake.id) });
    setSetup(null);
    reloadPage();
  };
  return (
    <div className="work-intake">
      {failure}
      {notice ? <div className="work-note" role="status">{say(locale, notice)}</div> : null}
      <IntakeIntro onOpenConnectors={onOpenConnectors} />
      <IntakeSourcesCard sources={overview.sources} workspaceName={workspaceName} actions={actions} />
      <IntakeGapNotice sources={overview.sources} actions={actions} />
      <IntakeList intakes={overview.intakes} workspaceId={workspaceId} reloadKey={reload} actions={actions}
        isSaved={(intake) => isSaved(saved, workspaceId, intake)} previewingId={previewingId} />
      {setup ? (
        <WorkIntakeSetupDrawer workspaceId={workspaceId} workspaceName={workspaceName} sources={overview.sources}
          workflowMode={workflowModeOf(overview.intakes)}
          target={setup} onClose={() => finishSetup(setup, false)} onOpenConnectors={() => { setSetup(null); onOpenConnectors(); }}
          onDone={(text) => { finishSetup(setup, true); setNotice(text); }} />
      ) : null}
    </div>
  );
}

function IntakeIntro({ onOpenConnectors }: { onOpenConnectors: () => void }) {
  const { t } = useFlowText();
  return (
    <p className="admin-panel__hint">
      {t("Which items flow from this Workspace's", "Welche Einträge aus den")}{" "}
      <button type="button" className="work-link" onClick={onOpenConnectors}>{t("connections", "Verbindungen")}</button>{" "}
      {t("into Work.", "dieses Workspace in den Arbeitsbereich übernommen werden.")}
    </p>
  );
}
