// The designer's side panel content for the selection: one box, an arrow, a group or several boxes.
// The builders are plain functions, not components: every selection renders the same SidePanel element, so the
// panel stays mounted while the selection changes.
import type { ReactNode } from "react";

import { say } from "../canvasText";
import { SidePanel } from "../../../../../layout/SidePanel";
import { EdgeInspector } from "./inspector/EdgeInspector";
import { kindName } from "./inspector/labels";
import { nodeConfigIssues } from "./inspector/nodeIssues";
import { NodeInspector } from "./inspector/NodeInspector";
import { edgeIssues } from "./inspector/patch";
import { boxName } from "./issues";
import { findNode, type DesignGroup, type DesignModel } from "./modelCore";
import { removable, route, updateEdge, updateNode } from "./modelEditing";
import { renameGroup } from "./modelGroups";
import type { DefEdge, DefNode, DesignerCatalog } from "./types";

type PanelFrame = { closePanel: () => void; close: ReactNode };
type PanelDesign = {
  model: DesignModel; catalog: DesignerCatalog; busy: boolean;
  change: (update: (current: DesignModel) => DesignModel, key?: string) => void;
};
type SelectionActions = { copySelection: () => void; deleteSelection: () => void };

function nodePanel(node: DefNode, { closePanel, close }: PanelFrame, { model, catalog, busy, change }: PanelDesign,
  { copySelection, deleteSelection, dirty, onOpenPhase }: SelectionActions & { dirty: boolean; onOpenPhase: (id: string) => void }) {
  return (
    <SidePanel mode="page" title={node.label || kindName(node.type)} subtitle={kindName(node.type)} onClose={closePanel}
      headerActions={close} testId="designer-panel"
      footer={(
        <>
          {node.type === "phase" ? (
            <button type="button" className="admin-panel__action-btn" disabled={dirty}
              title={dirty ? say("Save the draft first", "Zuerst den Entwurf speichern") : say("Open this step's steps and checks on their own canvas", "Schritte und Prüfungen separat öffnen")}
              onClick={() => onOpenPhase(node.id)}>{say("Open steps", "Schritte öffnen")}</button>
          ) : null}
          {removable(node) ? (
            <>
              <button type="button" className="admin-panel__action-btn" onClick={copySelection}>{say("Copy", "Kopieren")}</button>
              <button type="button" className="admin-panel__action-btn" onClick={deleteSelection}>{say("Delete", "Löschen")}</button>
            </>
          ) : null}
        </>
      )}>
      <NodeInspector node={node} nodes={model.nodes} edges={model.edges} catalog={catalog} editable={!busy}
        issues={nodeConfigIssues(node, model.nodes, catalog)}
        onChange={(patch) => change((current) => updateNode(current, node.id, patch), `node:${node.id}`)}
        onRoute={(when, target) => change((current) => route(current, node.id, when, target))} />
    </SidePanel>
  );
}

function edgePanel(edge: DefEdge, { closePanel, close }: PanelFrame, { model, catalog, busy, change }: PanelDesign,
  deleteSelection: () => void) {
  return (
    <SidePanel mode="page" title={edge.kind === "loop" ? say("Way back", "Rückweg") : say("Arrow", "Pfeil")}
      subtitle={`${boxName(findNode(model, edge.source))} → ${boxName(findNode(model, edge.target))}`}
      onClose={closePanel} headerActions={close} testId="designer-panel"
      footer={<button type="button" className="admin-panel__action-btn" onClick={deleteSelection}>{say("Delete", "Löschen")}</button>}>
      <EdgeInspector edge={edge} edges={model.edges} nodes={model.nodes} catalog={catalog} editable={!busy}
        issues={edgeIssues(edge, model.edges, model.nodes, catalog)}
        onChange={(patch) => change((current) => updateEdge(current, edge.id, patch), `edge:${edge.id}`)} />
    </SidePanel>
  );
}

function groupPanel(group: DesignGroup, { closePanel, close }: PanelFrame, change: PanelDesign["change"],
  currentGroups: DesignGroup[], ungroup: () => void) {
  return (
    <SidePanel mode="page" title={group.label || say("Group", "Gruppe")} subtitle={say(`Group · ${group.members.length} boxes`, `Gruppe · ${group.members.length} Boxen`)} onClose={closePanel}
      headerActions={close} testId="designer-panel"
      footer={<button type="button" className="admin-panel__action-btn" onClick={ungroup}>{say("Ungroup", "Auflösen")}</button>}>
      <div className="aw-inspector dsi">
        <label className="admin-panel__field">
          <span>{say("Name of the group", "Name der Gruppe")}</span>
          <input className="admin-panel__input" value={group.label}
            onChange={(event) => change((current) => renameGroup(current, group.id, event.target.value, currentGroups), `group:${group.id}`)} />
        </label>
        <p className="admin-panel__hint">{say("A group is only how the chart is drawn: it folds into one box. Ungroup keeps every box.", "Eine Gruppe fasst Boxen nur in der Ansicht zusammen. Beim Auflösen bleiben alle Boxen erhalten.")}</p>
      </div>
    </SidePanel>
  );
}

function multiSelectionPanel(selectedNodes: DefNode[], { closePanel, close }: PanelFrame,
  { copySelection, deleteSelection }: SelectionActions, groupSelection: () => void) {
  return (
    <SidePanel mode="page" title={say(`${selectedNodes.length} boxes`, `${selectedNodes.length} Boxen`)} subtitle={say("Selected", "Ausgewählt")} onClose={closePanel} headerActions={close}
      testId="designer-panel"
      footer={(
        <>
          <button type="button" className="admin-panel__action-btn" onClick={groupSelection}>{say("Group", "Gruppieren")}</button>
          <button type="button" className="admin-panel__action-btn" onClick={copySelection}>{say("Copy", "Kopieren")}</button>
          <button type="button" className="admin-panel__action-btn" onClick={deleteSelection}>{say("Delete", "Löschen")}</button>
        </>
      )}>
      <p className="admin-panel__hint">{selectedNodes.map((item) => item.label || kindName(item.type)).join(" · ")}</p>
    </SidePanel>
  );
}

export function designerSidePanel({
  node, edge, group, selectedNodes, model, catalog, busy, dirty, currentGroups, change, closePanel,
  copySelection, deleteSelection, groupSelection, ungroup, onOpenPhase,
}: PanelDesign & SelectionActions & {
  node: DefNode | null; edge: DefEdge | undefined; group: DesignGroup | null; selectedNodes: DefNode[];
  dirty: boolean; currentGroups: DesignGroup[];
  closePanel: () => void; groupSelection: () => void; ungroup: () => void; onOpenPhase: (id: string) => void;
}) {
  const close = (
    <button type="button" className="ds-panel__close" aria-label={say("Close the panel", "Bereich schließen")} onClick={closePanel}>✕</button>
  );
  const frame: PanelFrame = { closePanel, close };
  const design: PanelDesign = { model, catalog, busy, change };
  if (node) return nodePanel(node, frame, design, { copySelection, deleteSelection, dirty, onOpenPhase });
  if (edge) return edgePanel(edge, frame, design, deleteSelection);
  if (group) return groupPanel(group, frame, change, currentGroups, ungroup);
  if (selectedNodes.length > 1) return multiSelectionPanel(selectedNodes, frame, { copySelection, deleteSelection }, groupSelection);
  return null;
}
