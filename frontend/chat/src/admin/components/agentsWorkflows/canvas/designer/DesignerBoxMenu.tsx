// The designer's box menu: connect the box to another one, copy or delete it.
import { say } from "../canvasText";
import { kindName } from "./inspector/labels";
import { removable } from "./modelEditing";
import { type DesignModel } from "./modelCore";
import type { DefNode } from "./types";

export function DesignerBoxMenu({ menu, menuNode, model, connectBoxes, setMenu, copySelection, deleteSelection }: {
  menu: { id: string; connect: boolean }; menuNode: DefNode; model: DesignModel;
  connectBoxes: (source: string, target: string) => void;
  setMenu: (menu: { id: string; connect: boolean } | null) => void;
  copySelection: () => void; deleteSelection: () => void;
}) {
  return (
    <div className="dsg__menu" role="menu" aria-label={`${menuNode.label || kindName(menuNode.type)}: ${say("actions", "Aktionen")}`}>
      <strong>{menuNode.label || kindName(menuNode.type)}</strong>
      {menu.connect ? (
        <>
          <span className="admin-panel__hint">{say("Connect to…", "Verbinden mit…")}</span>
          {model.nodes.filter((item) => item.id !== menuNode.id && item.type !== "start").map((item) => (
            <button key={item.id} type="button" role="menuitem" className="admin-panel__action-btn" data-testid="designer-connect-target"
              data-node-id={item.id} onClick={() => connectBoxes(menuNode.id, item.id)}>
              {item.label || kindName(item.type)} ({kindName(item.type)})
            </button>
          ))}
        </>
      ) : (
        <>
          {menuNode.type !== "outcome" ? (
            <button type="button" role="menuitem" className="admin-panel__action-btn" data-testid="designer-connect-to"
              onClick={() => setMenu({ id: menuNode.id, connect: true })}>{say("Connect to…", "Verbinden mit…")}</button>
          ) : null}
          {removable(menuNode) ? (
            <>
              <button type="button" role="menuitem" className="admin-panel__action-btn" onClick={() => { copySelection(); setMenu(null); }}>{say("Copy", "Kopieren")}</button>
              <button type="button" role="menuitem" className="admin-panel__action-btn" onClick={() => { deleteSelection(); setMenu(null); }}>{say("Delete", "Löschen")}</button>
            </>
          ) : null}
        </>
      )}
      <button type="button" className="admin-panel__action-btn" onClick={() => setMenu(null)}>{say("Cancel", "Abbrechen")}</button>
    </div>
  );
}
