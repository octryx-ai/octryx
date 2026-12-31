// The React Flow chart inside the phased canvas: boxes, arrows, their arrow heads and the overview map.
import { Background, BackgroundVariant, MiniMap, ReactFlow } from "@xyflow/react";
import type { canvasAria } from "./canvasAria";
import { say } from "./canvasText";
import type { EdgeTone } from "./phasedGraphTypes";
import type { ArrowData, BoxData, CanvasEditing } from "./phasedCanvasTypes";
import { PhasedArrow, PhasedBox, PhasedGroup } from "./PhasedCanvasNodes";
import type { usePhasedCanvasElements } from "./usePhasedCanvasElements";

// Lower than the flow builder's 0.2: a long workflow (40+ boxes) still fits as a whole on "Fit view".
export const MIN_ZOOM = 0.1;
const nodeTypes = { phasedBox: PhasedBox, phasedGroup: PhasedGroup };
const edgeTypes = { phasedArrow: PhasedArrow };
// Loops are badges, never arrows.
const TONES: EdgeTone[] = ["success", "failure", "neutral", "loop"];

export function ArrowHeads() {
  return (
    <svg className="aw-pcanvas__defs" aria-hidden="true" width="0" height="0">
      <defs>
        {TONES.map((tone) => (
          <marker key={tone} id={`aw-arrowhead-${tone}`} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7"
            markerHeight="7" orient="auto-start-reverse" markerUnits="strokeWidth">
            <path d="M 0 0 L 10 5 L 0 10 z" className={`aw-parrow__head aw-parrow__head--${tone}`} />
          </marker>
        ))}
      </defs>
    </svg>
  );
}

function ChartOverview() {
  return (
    <MiniMap pannable zoomable bgColor="var(--panel-elevated)" maskColor="color-mix(in srgb, var(--panel-strong) 72%, transparent)"
      maskStrokeColor="var(--accent)"
      nodeClassName={(node) => (node.type === "phasedGroup" ? "aw-pmini aw-pmini--group" : `aw-pmini aw-pmini--${(node.data as BoxData).family}`)}
      ariaLabel={say("Overview of the workflow", "Übersicht des Workflows")} />
  );
}

type PhasedCanvasFlowProps = {
  elements: Pick<ReturnType<typeof usePhasedCanvasElements>, "nodes" | "edges" | "onNodesChange" | "onDragStop">;
  aria: ReturnType<typeof canvasAria>;
  editable: boolean;
  edit?: CanvasEditing;
  onReady: () => void;
  onMoved: () => void;
  onHover: (id: string | null) => void;
  onSelectNode: (id: string, add: boolean) => void;
  onClear: () => void;
};

export function PhasedCanvasFlow({
  elements, aria, editable, edit, onReady, onMoved, onHover, onSelectNode, onClear,
}: PhasedCanvasFlowProps) {
  const { nodes, edges, onNodesChange, onDragStop } = elements;
  const editing = Boolean(edit);
  return (
    <ReactFlow
      nodes={nodes}
      edges={edges}
      nodeTypes={nodeTypes}
      edgeTypes={edgeTypes}
      ariaLabelConfig={aria}
      onNodesChange={onNodesChange}
      onInit={onReady}
      // Only a person's own pan or zoom carries an event.
      onMoveStart={(event) => { if (event) onMoved(); }}
      onNodeDragStop={(_, node, dragged) => onDragStop(dragged.length ? dragged : [node])}
      onNodeClick={(event, node) => onSelectNode(node.id, event.shiftKey || event.metaKey || event.ctrlKey)}
      onNodeMouseEnter={(_, node) => onHover(node.id)}
      onNodeMouseLeave={() => onHover(null)}
      onEdgeClick={(_, item) => { if (edit) (item.data as ArrowData | undefined)?.onSelect?.(); }}
      onPaneClick={onClear}
      onConnect={(connection) => {
        if (edit && connection.source && connection.target) edit.onConnect(connection.source, connection.target);
      }}
      connectionRadius={36}
      nodesDraggable={editable}
      nodesConnectable={editing}
      edgesFocusable={false}
      elementsSelectable
      deleteKeyCode={null}
      minZoom={MIN_ZOOM}
      maxZoom={1.5}
      proOptions={{ hideAttribution: true }}
    >
      <Background variant={BackgroundVariant.Dots} gap={20} size={1} color="var(--border-soft)" />
      {editing ? null : <ChartOverview />}
    </ReactFlow>
  );
}
