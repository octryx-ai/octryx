// Designer saving and publishing: save a draft version, publish, or request publishing from a second admin.
import type { ReadJsonFn } from "../../../../hooks/useAdminTabLoader.types";
import { errorMessage, type CanvasMessage } from "../canvasText";
import { publishedNotice, PUBLISH_FAILED, flowPublishPath, flowReviewPath, phasedDefinitionPath, publishProblem, type PhasedView } from "../phasedWorkflowModel";
import { post } from "./designerEditorHelpers";
import { toDefinition } from "./modelDefinition";
import { type DesignModel } from "./modelCore";

export function createDesignerPublishing({
  readJson, view, model, named, onView, onReload, setBusy, setProblem, setNotice,
}: {
  readJson: ReadJsonFn; view: PhasedView; model: DesignModel; named: string;
  onView: (view: PhasedView) => void; onReload: () => Promise<void>;
  setBusy: (busy: boolean) => void; setProblem: (problem: CanvasMessage | null) => void; setNotice: (notice: CanvasMessage | null) => void;
}) {
  const save = async () => {
    setBusy(true);
    setProblem(null);
    try {
      const next = await readJson<PhasedView>(phasedDefinitionPath(view.flow_id), post({
        base_version_id: view.version_id, definition: toDefinition(model), ...(named && named !== view.title ? { title: named } : {}),
      }));
      onView(next);
      const errors = next.validation_report.errors.length;
      setNotice([`Saved as draft v${next.version}.${errors ? " Fix the problems listed above before publishing." : " It can be published."}`,
        `Entwurf v${next.version} gespeichert. ${errors ? "Beheben Sie vor der Veröffentlichung die aufgeführten Probleme." : "Die Version kann veröffentlicht werden."}`]);
    } catch (error) {
      setProblem(errorMessage(error, ["The draft could not be saved.", "Der Entwurf konnte nicht gespeichert werden."]));
    } finally {
      setBusy(false);
    }
  };
  const publish = async () => {
    setBusy(true);
    setProblem(null);
    try {
      await readJson(flowPublishPath(view.version_id), post({}));
      setNotice(publishedNotice(view.version));
      await onReload();
    } catch (error) {
      setProblem(publishProblem(error, PUBLISH_FAILED));
    } finally {
      setBusy(false);
    }
  };
  // Four eyes (D2b2): the author asks; a second admin publishes.
  const requestPublishing = async () => {
    setBusy(true);
    setProblem(null);
    try {
      await readJson(flowReviewPath(view.version_id), post({}));
      setNotice(["Publishing requested. Another admin checks this version and publishes it.",
        "Veröffentlichung angefragt. Ein anderer Admin prüft diese Version und veröffentlicht sie."]);
      await onReload();
    } catch (error) {
      setProblem(errorMessage(error, ["Publishing could not be requested.", "Die Veröffentlichung konnte nicht angefragt werden."]));
    } finally {
      setBusy(false);
    }
  };
  return { save, publish, requestPublishing };
}
