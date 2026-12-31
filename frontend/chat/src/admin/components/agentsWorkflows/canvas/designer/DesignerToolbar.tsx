// The designer chart's toolbar: legend, history, selection, groups and layout buttons.
import { say } from "../canvasText";
import type { Dispatch, SetStateAction } from "react";

import { LegendKeys } from "../ChartLegend";
import { DirectionSwitch } from "../DirectionSwitch";
import { legendSwitchText, foldSwitchText } from "../canvasText";
import type { LayoutDirection } from "../phasedGraphLayout";
import type { GraphGroup } from "../phasedGraphTypes";
import { removable } from "./modelEditing";
import { setDirection } from "./modelDefinition";
import { type Clipboard } from "./modelClipboard";
import { type DesignModel } from "./modelCore";
import { type History } from "./modelHistory";
import type { DefEdge, DefNode } from "./types";

export function DesignerToolbar({
  legendOpen, setLegendOpen, history, doUndo, doRedo, selectedNodes, selected, clip, edge, copySelection, pasteClip,
  deleteSelection, groupSelection, groupOfSelection, ungroup, groups, allFolded, setFolded, direction, model, change,
}: {
  legendOpen: boolean; setLegendOpen: Dispatch<SetStateAction<boolean>>; history: History;
  doUndo: () => void; doRedo: () => void; selectedNodes: DefNode[]; selected: ReadonlySet<string>;
  clip: Clipboard | null; edge: DefEdge | undefined; copySelection: () => void; pasteClip: () => void;
  deleteSelection: () => void; groupSelection: () => void; groupOfSelection: string | null; ungroup: () => void;
  groups: GraphGroup[]; allFolded: boolean; setFolded: Dispatch<SetStateAction<ReadonlySet<string>>>;
  direction: LayoutDirection; model: DesignModel;
  change: (update: (current: DesignModel) => DesignModel, key?: string) => void;
}) {
  return (
    <>
      <span className="aw-pcanvas__legend">
        <button type="button" className="admin-panel__action-btn" aria-expanded={legendOpen} aria-controls="designer-legend"
          onClick={() => setLegendOpen((current) => !current)}>{legendSwitchText(legendOpen)}</button>
        {legendOpen ? (
          <span id="designer-legend" className="aw-pcanvas__keys" aria-label={say("Legend", "Legende")}>
            <LegendKeys />
            <span>{say("Drag from one box’s output to the next box.", "Ziehen Sie vom Ausgang einer Box zur nächsten Box.")}</span>
          </span>
        ) : null}
      </span>
      <span className="aw-toolgroup" role="group" aria-label={say("History", "Verlauf")}>
      <button type="button" className="admin-panel__action-btn" disabled={!history.past.length} onClick={doUndo} title={say("Undo (Ctrl+Z / ⌘Z)", "Rückgängig (Strg+Z / ⌘Z)")}>{say("Undo", "Rückgängig")}</button>
      <button type="button" className="admin-panel__action-btn" disabled={!history.future.length} onClick={doRedo} title={say("Redo (Ctrl+Shift+Z / ⌘⇧Z)", "Wiederholen (Strg+Umschalt+Z / ⌘⇧Z)")}>{say("Redo", "Wiederholen")}</button>
      </span>
      <span className="aw-toolgroup" role="group" aria-label={say("Selection", "Auswahl")}>
      <button type="button" className="admin-panel__action-btn" disabled={!selectedNodes.some(removable)} onClick={copySelection} title={say("Copy (Ctrl+C / ⌘C)", "Kopieren (Strg+C / ⌘C)")}>{say("Copy", "Kopieren")}</button>
      <button type="button" className="admin-panel__action-btn" disabled={!clip} onClick={pasteClip} title={say("Paste (Ctrl+V / ⌘V)", "Einfügen (Strg+V / ⌘V)")}>{say("Paste", "Einfügen")}</button>
      <button type="button" className="admin-panel__action-btn" disabled={!selectedNodes.some(removable) && !edge} onClick={deleteSelection}
        title={say("Delete (Delete key)", "Löschen (Entf)")}>{say("Delete", "Löschen")}</button>
      </span>
      <span className="aw-toolgroup" role="group" aria-label={say("Groups", "Gruppen")}>
      <button type="button" className="admin-panel__action-btn" disabled={!selected.size} onClick={groupSelection}
        title={say("Group the selected boxes (Shift+click selects several)", "Auswahl gruppieren (Umschalt+Klick zur Mehrfachauswahl)")}>{say("Group", "Gruppieren")}</button>
      <button type="button" className="admin-panel__action-btn" disabled={!groupOfSelection} onClick={ungroup}>{say("Ungroup", "Auflösen")}</button>
      {groups.length ? (
        <button type="button" className="admin-panel__action-btn"
          onClick={() => setFolded(allFolded ? new Set() : new Set(groups.map((item) => item.id)))}>
          {foldSwitchText(allFolded)}
        </button>
      ) : null}
      </span>
      <span className="aw-toolgroup" role="group" aria-label={say("Layout", "Anordnung")}>
      <DirectionSwitch direction={direction} onChange={(next) => change((current) => setDirection(current, next))} />
      <button type="button" className="admin-panel__action-btn" disabled={!Object.keys(model.positions).length}
        onClick={() => change((current) => ({ ...current, positions: {} }))} title={say("Put every box back where the automatic layout draws it", "Alle Boxen automatisch anordnen")}>
        {say("Auto-arrange", "Automatisch anordnen")}
      </button>
      </span>
    </>
  );
}
