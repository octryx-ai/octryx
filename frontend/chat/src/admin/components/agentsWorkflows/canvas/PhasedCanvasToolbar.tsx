// Toolbar of the phased workflow chart: legend, moved boxes (undo, save layout), folding, direction, auto-arrange.
import { useLocale } from "../../../../i18n/index";
import { foldSwitchText, legendSwitchText, say } from "./canvasText";
import { LegendKeys } from "./ChartLegend";
import { DirectionSwitch } from "./DirectionSwitch";
import type { LayoutDirection } from "./phasedGraphLayout";

type Props = {
  legendOpen: boolean;
  onToggleLegend: () => void;
  editable: boolean;
  unsavedLayout: boolean;
  busy: boolean;
  onUndoMoves: () => void;
  onSaveLayout: () => void;
  hasGroups: boolean;
  allFolded: boolean;
  onToggleFold: () => void;
  direction: LayoutDirection;
  onDirection: (direction: LayoutDirection) => void;
  arranged: boolean;
  onAutoArrange: () => void;
};

export function PhasedCanvasToolbar({ legendOpen, onToggleLegend, editable, unsavedLayout, busy, onUndoMoves, onSaveLayout,
  hasGroups, allFolded, onToggleFold, direction, onDirection, arranged, onAutoArrange }: Props) {
  useLocale();
  return (
    <>
      <span className="aw-pcanvas__legend">
        <button type="button" className="admin-panel__action-btn" aria-expanded={legendOpen} aria-controls="phased-legend"
          onClick={onToggleLegend}>
          {legendSwitchText(legendOpen)}
        </button>
        {legendOpen ? (
          <span id="phased-legend" className="aw-pcanvas__keys" aria-label={say("Legend", "Legende")}>
            <LegendKeys />
            <span className="aw-pbadge aw-pbadge--failure">{say("on failure →", "bei Fehler →")}</span>
          </span>
        ) : null}
      </span>
      {editable && !unsavedLayout ? (
        <span className="aw-pcanvas__hint">{say("Drag boxes to arrange them", "Boxen ziehen, um sie anzuordnen")}</span>
      ) : null}
      {editable && unsavedLayout ? (
        <span className="aw-toolgroup" role="group" aria-label={say("Moved boxes", "Verschobene Boxen")}>
          <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={onUndoMoves}>
            {say("Undo moves", "Verschieben rückgängig")}
          </button>
          <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={busy}
            data-testid="phased-save-layout" onClick={onSaveLayout}
            title={say("Saves where the boxes are as a new draft version; nothing about how the workflow runs changes",
              "Speichert die Positionen der Boxen als neue Entwurfsversion; am Ablauf des Workflows ändert sich nichts")}>
            {say("Save layout", "Anordnung speichern")}
          </button>
        </span>
      ) : null}
      <DirectionSwitch direction={direction} onChange={onDirection} />
      {hasGroups || editable ? (
        <span className="aw-toolgroup" role="group" aria-label={say("Layout", "Anordnung")}>
          {hasGroups ? (
            <button type="button" className="admin-panel__action-btn" onClick={onToggleFold}
              title={say("Show each phase with its checks as one box, or every box again; nothing moves",
                "Jede Phase mit ihren Prüfungen als eine Box zeigen oder wieder jede Box; nichts wird verschoben")}>
              {foldSwitchText(allFolded)}
            </button>
          ) : null}
          {editable ? (
            <button type="button" className="admin-panel__action-btn" disabled={busy || arranged} onClick={onAutoArrange}
              title={say("Put every box back where the automatic layout draws it",
                "Jede Box dorthin zurücksetzen, wo die automatische Anordnung sie zeichnet")}>
              {say("Auto-arrange", "Automatisch anordnen")}
            </button>
          ) : null}
        </span>
      ) : null}
    </>
  );
}
