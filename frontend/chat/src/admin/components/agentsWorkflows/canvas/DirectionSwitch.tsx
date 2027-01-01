// Which way the chart is drawn: both directions side by side, the current one pressed.
import { useLocale } from "../../../../i18n/index";
import { say } from "./canvasText";
import type { LayoutDirection } from "./phasedGraphLayout";

export function DirectionSwitch({ direction, onChange }: { direction: LayoutDirection; onChange: (direction: LayoutDirection) => void }) {
  useLocale();
  const choices: { value: LayoutDirection; arrow: string; label: string }[] = [
    { value: "tb", arrow: "↓", label: say("Top to bottom", "Von oben nach unten") },
    { value: "lr", arrow: "→", label: say("Left to right", "Von links nach rechts") },
  ];
  return (
    <span className="aw-toolgroup aw-direction" role="group" aria-label={say("Direction", "Richtung")}>
      {choices.map(({ value, arrow, label }) => (
        <button key={value} type="button" className="admin-panel__action-btn" aria-pressed={direction === value}
          data-testid={`canvas-direction-${value}`} onClick={() => { if (direction !== value) onChange(value); }}>
          <span aria-hidden="true">{arrow}</span> {label}
        </button>
      ))}
    </span>
  );
}
