// What a person does on the phased canvas: selecting boxes by click or key, moving them with the arrow keys and
// dropping a new box from the catalog.
import { useCallback, useMemo, type DragEvent, type KeyboardEvent } from "react";
import type { useReactFlow } from "@xyflow/react";
import type { NodeKind } from "./designer/types";
import { BOX_HEIGHT, BOX_WIDTH } from "./phasedGraphTypes";
import type { CanvasEditing, Placement } from "./phasedCanvasTypes";

// The drag payload of a catalog entry (designer/DesignerCatalogPanel).
export const BOX_DRAG_TYPE = "application/x-octryx-designer-box";

type SelectionInput = {
  placements: Map<string, Placement>;
  folded: ReadonlySet<string>;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  edit?: CanvasEditing;
};

export function usePhasedCanvasSelection({ placements, folded, selectedId, onSelect, edit }: SelectionInput) {
  const selectedIds = useMemo(() => edit?.selectedIds ?? new Set(selectedId ? [selectedId] : []), [edit, selectedId]);
  const select = useCallback((id: string, add: boolean) => {
    if (edit) edit.onSelectNode(id, add);
    else onSelect(id);
  }, [edit, onSelect]);
  const selectNode = (id: string, add: boolean) => {
    const placement = placements.get(id);
    if (placement && !folded.has(id)) return;
    // A folded group's box opens its first box.
    select(placement?.group.members[0] ?? id, add);
  };
  const clear = () => (edit ? edit.onClear() : onSelect(null));
  return { selectedIds, select, selectNode, clear };
}

// The box that has the keyboard focus itself, not a button inside it.
function focusedNodeId(target: EventTarget): string | null {
  const element = target as HTMLElement;
  return element.classList?.contains("react-flow__node") ? element.dataset.id ?? null : null;
}

type KeyInput = {
  editable: boolean;
  selectNode: (id: string, add: boolean) => void;
  clear: () => void;
  onKeyMoved: () => void;
};

// React Flow's own keyboard selection stays inside React Flow: the editor owns the selection, so it is told here.
export function canvasKeyHandlers({ editable, selectNode, clear, onKeyMoved }: KeyInput) {
  const onKeyDown = (event: KeyboardEvent) => {
    const id = focusedNodeId(event.target);
    if (!id) return;
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      selectNode(id, event.shiftKey || event.metaKey || event.ctrlKey);
    } else if (event.key === "Escape") clear();
  };
  const onKeyUp = (event: KeyboardEvent) => {
    if (editable && event.key.startsWith("Arrow") && focusedNodeId(event.target)) onKeyMoved();
  };
  return { onKeyDown, onKeyUp };
}

export function canvasDropHandlers(
  edit: CanvasEditing | undefined,
  screenToFlowPosition: ReturnType<typeof useReactFlow>["screenToFlowPosition"],
) {
  const onDragOver = (event: DragEvent) => {
    if (!edit || !event.dataTransfer.types.includes(BOX_DRAG_TYPE)) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = "copy";
  };
  const onDrop = (event: DragEvent) => {
    const kind = edit ? event.dataTransfer.getData(BOX_DRAG_TYPE) : "";
    if (!edit || !kind) return;
    event.preventDefault();
    const at = screenToFlowPosition({ x: event.clientX, y: event.clientY });
    edit.onDropBox(kind as NodeKind, { x: at.x - BOX_WIDTH / 2, y: at.y - BOX_HEIGHT / 2 });
  };
  return { onDragOver, onDrop };
}
