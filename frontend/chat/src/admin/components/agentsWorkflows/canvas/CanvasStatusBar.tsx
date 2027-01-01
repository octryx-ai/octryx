// The line under the canvas: how many boxes there are, which way the run goes, what is selected, and the list's switch.
import { useLocale } from "../../../../i18n/index";
import { selectionWords } from "./canvasListModel";
import { BOX, BOXES, countOf, say } from "./canvasText";
import { STEP_LIST_ID } from "./CanvasStepList";
import type { LayoutDirection } from "./phasedGraphLayout";
import type { PhasedGraph } from "./phasedGraphTypes";

export function CanvasStatusBar({ graph, direction, selectedIds, selectedEdgeId, listOpen, onToggleList }: {
  graph: PhasedGraph; direction: LayoutDirection; selectedIds: ReadonlySet<string>; selectedEdgeId: string | null;
  listOpen: boolean; onToggleList: () => void;
}) {
  useLocale();
  return (
    <div className="aw-pstatus" data-testid="canvas-status">
      <button type="button" className="admin-panel__action-btn aw-pstatus__list" aria-expanded={listOpen}
        aria-controls={listOpen ? STEP_LIST_ID : undefined} data-testid="canvas-list-toggle" onClick={onToggleList}>
        {listOpen ? say("Hide list", "Liste ausblenden") : say("Show as list", "Als Liste zeigen")}
      </button>
      <span className="aw-pstatus__facts">
        {countOf(graph.boxes.length, BOX, BOXES)}
        {" · "}
        {direction === "lr" ? say("runs left to right →", "läuft von links nach rechts →")
          : say("runs top to bottom ↓", "läuft von oben nach unten ↓")}
      </span>
      <span className="aw-pstatus__selection" role="status">{selectionWords(graph, selectedIds, selectedEdgeId)}</span>
    </div>
  );
}
