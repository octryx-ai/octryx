// Server actions of the phased workflow view: save layout, edit as draft and publish.
import type { ReadJsonFn } from "../../../hooks/useAdminTabLoader.types";
import { errorMessage, type CanvasMessage } from "./canvasText";
import { positionsToSave } from "./phasedGraphLayout";
import { type Point } from "./phasedGraphTypes";
import {
  flowPublishPath,
  phasedDefinitionPath,
  phasedLayoutPath,
  PUBLISH_FAILED,
  publishedNotice,
  publishProblem,
  type PhasedView,
} from "./phasedWorkflowModel";

const post = (body: unknown): RequestInit => ({
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});

type Input = {
  flowId: string;
  readJson: ReadJsonFn;
  view: PhasedView | null;
  positions: Map<string, Point>;
  layoutPositions: Map<string, Point>;
  setBusy: (busy: boolean) => void;
  setProblem: (problem: CanvasMessage | null) => void;
  setNotice: (notice: CanvasMessage | null) => void;
  setView: (view: PhasedView) => void;
  load: () => Promise<void>;
};

function layoutSavedNotice(view: PhasedView, next: PhasedView): CanvasMessage {
  const live = next.published_version;
  return next.version === view.version
    ? ["The layout is unchanged.", "Die Anordnung ist unverändert."]
    : [`Layout saved in draft v${next.version}.${live ? ` Runs keep using published v${live} until you publish.` : ""}`,
      `Anordnung in Entwurf v${next.version} gespeichert.${live ? ` Läufe verwenden weiter die veröffentlichte v${live}, bis Sie veröffentlichen.` : ""}`];
}

function draftMadeNotice(view: PhasedView, next: PhasedView): CanvasMessage {
  return [
    `Draft v${next.version} made from v${view.version}${view.composite
      ? "; it no longer follows its building blocks" : ""}. Runs keep using v${view.version} until you publish.`,
    `Entwurf v${next.version} aus v${view.version} erstellt${view.composite
      ? "; er folgt seinen Bausteinen nicht mehr" : ""}. Läufe verwenden weiter v${view.version}, bis Sie veröffentlichen.`,
  ];
}

export function phasedEditorActions({ flowId, readJson, view, positions, layoutPositions, setBusy, setProblem, setNotice,
  setView, load }: Input) {
  const saveLayout = async () => {
    if (!view) return;
    setBusy(true);
    setProblem(null);
    try {
      const next = await readJson<PhasedView>(phasedLayoutPath(flowId), post({
        base_version_id: view.version_id,
        positions: positionsToSave(positions, layoutPositions),
      }));
      setView(next);
      setNotice(layoutSavedNotice(view, next));
    } catch (error) {
      setProblem(errorMessage(error, ["The layout could not be saved.", "Die Anordnung konnte nicht gespeichert werden."]));
    } finally {
      setBusy(false);
    }
  };

  // A draft of the published version, opened in the designer.
  const editAsDraft = async () => {
    if (!view?.definition) return;
    setBusy(true);
    setProblem(null);
    try {
      // A workflow built from fragments is detached: the draft keeps its boxes as a plain workflow you can change.
      const next = await readJson<PhasedView>(phasedDefinitionPath(flowId), post({
        base_version_id: view.version_id, definition: view.definition, ...(view.composite ? { detach: true } : {}),
      }));
      setView(next);
      setNotice(draftMadeNotice(view, next));
    } catch (error) {
      setProblem(errorMessage(error, ["The draft could not be made.", "Der Entwurf konnte nicht erstellt werden."]));
    } finally {
      setBusy(false);
    }
  };

  const publish = async () => {
    if (!view) return;
    setBusy(true);
    setProblem(null);
    try {
      await readJson(flowPublishPath(view.version_id), post({}));
      setNotice(publishedNotice(view.version));
      await load();
    } catch (error) {
      setProblem(publishProblem(error, PUBLISH_FAILED));
    } finally {
      setBusy(false);
    }
  };

  return { saveLayout, editAsDraft, publish };
}
