// The designer's box catalog (D2b1): every kind of box in plain words. Drag one onto the canvas (it lands where it is
// dropped) or click it (it lands on a free spot and is selected).
import { say } from "../canvasText";
import { BOX_DRAG_TYPE } from "../PhasedCanvas";
import { FamilyIcon } from "../PhasedCanvasNodes";
import { nodeFamily } from "../phasedGraphWords";
import { kindName } from "./inspector/labels";
import type { NodeKind } from "./types";

const CATALOG_KINDS: { kind: NodeKind; hint: [string, string] }[] = [
  { kind: "phase", hint: ["An agent does the work", "Ein Agent erledigt die Arbeit"] },
  { kind: "gate", hint: ["Checks the work: passed or failed", "Prüft, ob die Arbeit bestanden hat"] },
  { kind: "decision", hint: ["Branches on a result", "Verzweigt je nach Ergebnis"] },
  { kind: "approval", hint: ["A person approves or rejects", "Eine Person genehmigt oder lehnt ab"] },
  { kind: "user_confirmation", hint: ["A person confirms or asks for changes", "Eine Person bestätigt oder bittet um Änderungen"] },
  { kind: "user_conversation", hint: ["Asks a person a question", "Stellt einer Person eine Frage"] },
  { kind: "platform_action", hint: ["Branch, push, pull request", "Branch, Push oder Pull Request"] },
  { kind: "watch", hint: ["Waits for CI, a merge, a status", "Wartet auf CI, Merge oder Status"] },
  { kind: "sub_workflow", hint: ["Runs another workflow", "Führt einen anderen Workflow aus"] },
  { kind: "review", hint: ["A second agent reviews the change", "Ein zweiter Agent prüft die Änderung"] },
  { kind: "parallel_work", hint: ["Several agents work side by side on the coordinator's plan", "Mehrere Agenten arbeiten parallel am Plan"] },
  { kind: "pause", hint: ["Waits until a person continues", "Wartet, bis eine Person fortfährt"] },
  { kind: "outcome", hint: ["The workflow ends here", "Hier endet der Workflow"] },
];

export function DesignerCatalogPanel({ onAdd, disabled }: { onAdd: (kind: NodeKind) => void; disabled?: boolean }) {
  return (
    <aside className="dsg__catalog aw-pcanvas" aria-label={say("Boxes", "Boxen")}>
      <h3>{say("Boxes", "Boxen")}</h3>
      <p className="dsg__hint">{say("Drag a box onto the canvas, or click it.", "Box anklicken oder auf die Zeichenfläche ziehen.")}</p>
      {CATALOG_KINDS.map(({ kind, hint }) => (
        <button key={kind} type="button" className={`dsg__item aw-pbox--${nodeFamily(kind)}`} draggable={!disabled}
          disabled={disabled} data-testid="designer-catalog-item" data-kind={kind} title={say(...hint)}
          onDragStart={(event) => {
            event.dataTransfer.setData(BOX_DRAG_TYPE, kind);
            event.dataTransfer.effectAllowed = "copy";
          }}
          onClick={() => onAdd(kind)}>
          <span className="dsg__item-icon"><FamilyIcon family={nodeFamily(kind)} /></span>
          <span className="dsg__item-text">
            <span className="dsg__item-name">{kindName(kind)}</span>
            <span className="dsg__item-hint">{say(...hint)}</span>
          </span>
        </button>
      ))}
    </aside>
  );
}
