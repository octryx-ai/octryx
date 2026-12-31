// The canvas's view controls: zoom, the whole chart, its start and the selected box. Large enough to touch.
import { useReactFlow, useStore } from "@xyflow/react";
import { useLocale } from "../../../../i18n/index";
import { say } from "./canvasText";
import "./canvasControls.css";

const ICONS = {
  zoomIn: "M8 3v10 M3 8h10",
  zoomOut: "M3 8h10",
  fit: "M2 6V2h4 M10 2h4v4 M14 10v4h-4 M6 14H2v-4",
  start: "M3 2v12 M6 8h8 M10 4l4 4-4 4",
  selected: "M8 1v3 M8 12v3 M1 8h3 M12 8h3 M8 5.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z",
};

function ControlButton({ icon, label, disabled, testId, onClick }: {
  icon: keyof typeof ICONS; label: string; disabled?: boolean; testId?: string; onClick: () => void;
}) {
  return (
    <button type="button" className="aw-pcontrols__btn" aria-label={label} title={label} disabled={disabled} data-testid={testId}
      onClick={onClick}>
      <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d={ICONS[icon]} /></svg>
    </button>
  );
}

type CanvasControlsProps = {
  onFit: () => void;
  onStart?: () => void;
  /** Brings the selected box into view; null while no single box is selected. */
  onShowSelected?: (() => void) | null;
  /** The person changed the zoom: the framing keeps it. */
  onZoomed?: () => void;
};

export function CanvasControls({ onFit, onStart, onShowSelected, onZoomed }: CanvasControlsProps) {
  useLocale();
  const { zoomIn, zoomOut } = useReactFlow();
  const zoom = useStore((state) => state.transform[2]);
  const atMin = useStore((state) => state.transform[2] <= state.minZoom);
  const atMax = useStore((state) => state.transform[2] >= state.maxZoom);
  const change = (step: typeof zoomIn) => {
    onZoomed?.();
    void step();
  };
  return (
    <div className="aw-pcontrols" role="group" aria-label={say("View", "Ansicht")} data-testid="canvas-controls">
      <ControlButton icon="zoomIn" label={say("Zoom in", "Vergrößern")} disabled={atMax === true} onClick={() => change(zoomIn)} />
      <span className="aw-pcontrols__zoom" aria-label={say("Zoom level", "Zoomstufe")} role="img" data-testid="canvas-zoom">
        {typeof zoom === "number" ? `${Math.round(zoom * 100)}%` : ""}
      </span>
      <ControlButton icon="zoomOut" label={say("Zoom out", "Verkleinern")} disabled={atMin === true} onClick={() => change(zoomOut)} />
      <ControlButton icon="fit" label={say("Fit view", "Alles anzeigen")} testId="canvas-fit" onClick={onFit} />
      {onStart ? <ControlButton icon="start" label={say("Go to start", "Zum Anfang")} testId="canvas-start" onClick={onStart} /> : null}
      {onShowSelected !== undefined ? (
        <ControlButton icon="selected" label={say("Show the selected box", "Gewählte Box anzeigen")} disabled={!onShowSelected}
          onClick={() => onShowSelected?.()} />
      ) : null}
    </div>
  );
}
