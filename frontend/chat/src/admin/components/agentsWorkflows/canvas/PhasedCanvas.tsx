// The flow chart of a workflow that runs in phases (D2b1): one box per node, coloured and
// marked by its kind, one labelled arrow per way forward. Loops and exits into an end of the error path are badges on
// their box; a click on one opens the box it leads to. A box where a person decides on the error path (the pause
// after a failed step) is drawn with thin arrows, shown while it or the box before it is selected or hovered. A
// group is a frame that folds into one box and unfolds again. Boxes and groups can be dragged; a click opens the
// box's panel. While the workflow is edited (D2b1, `edit`), boxes are dropped from the catalog, connected from their
// out port to another box, and every arrow has a handle that selects it; the editor owns selection and changes.
import { useMemo, useState, type ReactNode } from "react";
import { useReactFlow, useStore } from "@xyflow/react";
import "@xyflow/react/dist/style.css";

import { useLocale } from "../../../../i18n/index";
import { canvasAria } from "./canvasAria";
import { CanvasControls } from "./CanvasControls";
import { CanvasStatusBar } from "./CanvasStatusBar";
import { CanvasStepList } from "./CanvasStepList";
import { inLocale } from "./canvasText";
import type { PhasedGraph, Point } from "./phasedGraphTypes";
import { type GraphLayout } from "./phasedGraphLayout";
import type { CanvasEditing } from "./phasedCanvasTypes";
import { ArrowHeads, MIN_ZOOM, PhasedCanvasFlow } from "./PhasedCanvasFlow";
import { usePhasedCanvasElements } from "./usePhasedCanvasElements";
import { usePhasedCanvasFraming } from "./usePhasedCanvasFraming";
import { canvasDropHandlers, canvasKeyHandlers, usePhasedCanvasSelection } from "./usePhasedCanvasInteractions";
import "./canvasSurface.css";

export { BOX_DRAG_TYPE } from "./usePhasedCanvasInteractions";

type PhasedCanvasProps = {
  graph: PhasedGraph;
  layout: GraphLayout;
  positions: Map<string, Point>;
  // Groups shown as one box.
  folded: ReadonlySet<string>;
  onFold: (groupId: string, fold: boolean) => void;
  // Boxes can be moved (a published version's layout, or a draft being edited).
  editable: boolean;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  // Where dragged boxes now stand (a dragged group moves all its boxes).
  onMove: (moves: Array<[string, Point]>) => void;
  onOpenPhase: (id: string) => void;
  toolbar: ReactNode;
  edit?: CanvasEditing;
};

export function PhasedCanvas({
  graph, layout, positions, folded, onFold, editable, selectedId, onSelect, onMove, onOpenPhase, toolbar, edit,
}: PhasedCanvasProps) {
  const locale = useLocale();
  const { setViewport, screenToFlowPosition, setCenter, getZoom } = useReactFlow();
  const width = useStore((state) => state.width);
  const height = useStore((state) => state.height);
  const editing = Boolean(edit);
  const lr = layout.direction === "lr";
  // The box under the pointer: its thin error-path arrows show (as for the selected box).
  const [hovered, setHovered] = useState<string | null>(null);
  const [listOpen, setListOpen] = useState(false);
  const aria = useMemo(() => inLocale(locale, () => canvasAria(editable)), [locale, editable]);

  const elements = usePhasedCanvasElements({
    graph, layout, positions, folded, onFold, editable, selectedId, onSelect, onMove, onOpenPhase, edit, editing, lr, hovered,
  });
  const { drawn, placements, heights, onKeyMoved } = elements;
  const { setReady, fitAll, goToStart, showBox, markMoved } = usePhasedCanvasFraming({
    graph, layout, positions, drawn, folded, heights, width, height, minZoom: MIN_ZOOM, editing, lr, edit,
    view: { setViewport, setCenter, getZoom },
  });
  const { selectedIds, select, selectNode, clear } = usePhasedCanvasSelection({ placements, folded, selectedId, onSelect, edit });

  const [onlySelected] = selectedIds;
  return (
    <div className="aw-pcanvas">
      <div className="aw-pcanvas__toolbar">{toolbar}</div>
      <div className="flow-canvas">
        {listOpen ? (
          <CanvasStepList graph={graph} isSelected={(id) => selectedIds.has(id)} onMenu={edit?.onMenu}
            onSelect={(id, add) => { select(id, add); showBox(id); }} />
        ) : null}
        <div className="flow-canvas__graph" data-testid={editing ? "designer-canvas" : "phased-canvas"}
          {...canvasDropHandlers(edit, screenToFlowPosition)}
          {...canvasKeyHandlers({ editable, selectNode, clear, onKeyMoved })}>
          <ArrowHeads />
          <PhasedCanvasFlow elements={elements} aria={aria} editable={editable} edit={edit} onReady={() => setReady(true)}
            onMoved={markMoved} onHover={setHovered} onSelectNode={selectNode} onClear={clear} />
          <CanvasControls onFit={fitAll} onStart={goToStart} onZoomed={markMoved}
            onShowSelected={selectedIds.size === 1 ? () => showBox(onlySelected) : null} />
        </div>
      </div>
      <CanvasStatusBar graph={graph} direction={layout.direction} selectedIds={selectedIds} selectedEdgeId={edit?.selectedEdgeId ?? null}
        listOpen={listOpen} onToggleList={() => setListOpen((open) => !open)} />
    </div>
  );
}
