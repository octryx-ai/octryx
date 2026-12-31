// The chart's list beside the canvas: each box is a button that selects it as a click on the chart does, and says
// where its results lead. While editing, ⋯ opens the box's menu (connect, copy, delete) without a pointer.
import { useMemo } from "react";
import { useLocale } from "../../../../i18n/index";
import { say } from "./canvasText";
import { listSteps, type ListWay } from "./canvasListModel";
import type { PhasedGraph } from "./phasedGraphTypes";

export const STEP_LIST_ID = "workflow-step-list";

type CanvasStepListProps = {
  graph: PhasedGraph;
  isSelected: (id: string) => boolean;
  onSelect: (id: string, add: boolean) => void;
  onMenu?: (id: string) => void;
};

function Ways({ ways }: { ways: ListWay[] }) {
  if (!ways.length) return null;
  return (
    <span className="aw-plist__ways">
      {ways.map((way) => (
        <span key={way.key}>
          {way.label ? `${way.label} ` : ""}{way.back ? say("↻ back to", "↻ zurück zu") : "→"} {way.target}
        </span>
      ))}
    </span>
  );
}

export function CanvasStepList({ graph, isSelected, onSelect, onMenu }: CanvasStepListProps) {
  useLocale();
  const steps = useMemo(() => listSteps(graph), [graph]);
  return (
    <nav id={STEP_LIST_ID} className="aw-plist" aria-label={say("Boxes in the order of the run", "Boxen in der Reihenfolge des Laufs")}
      data-testid="canvas-step-list">
      <ol className="aw-plist__steps">
        {steps.map((step) => (
          <li key={step.id} className="aw-plist__row">
            <button type="button" className={`aw-plist__step${isSelected(step.id) ? " is-selected" : ""}`} aria-pressed={isSelected(step.id)}
              data-testid="canvas-step" data-step-id={step.id}
              onClick={(event) => onSelect(step.id, event.shiftKey || event.metaKey || event.ctrlKey)}>
              <span className="aw-plist__title">{step.title}</span>
              <span className="aw-plist__kind">{step.kindLabel}</span>
              <Ways ways={step.ways} />
            </button>
            {onMenu ? (
              <button type="button" className="aw-plist__menu" aria-label={say(`More for ${step.title}`, `Mehr zu ${step.title}`)}
                title={say("Connect, copy or delete", "Verbinden, kopieren oder löschen")} onClick={() => onMenu(step.id)}>⋯</button>
            ) : null}
          </li>
        ))}
      </ol>
    </nav>
  );
}
