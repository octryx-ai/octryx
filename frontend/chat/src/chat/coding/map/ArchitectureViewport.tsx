import { useId, useRef, type CSSProperties, type ReactNode } from "react";

import { text, useLocale } from "../../../i18n/index";
import { moveByKey, revealFocused, usePointerGestures } from "./architectureGestures";
import { useArchitectureCamera, type ArchitectureCamera } from "./useArchitectureCamera";
import { dotGap, MAX_ZOOM, ZOOM_STEP, type Box } from "./viewportMath";
import { resetScroll } from "./viewportSurface";
import "./architectureViewport.css";

type ArchitectureViewportProps = {
  /** World size in px. */
  width: number;
  height: number;
  children: ReactNode;
  /** A new box requests focus, even when its coordinates match the last request. */
  focus?: Box | null;
  resetFocus?: Box | null;
};

export function ArchitectureViewport({ width, height, children, focus, resetFocus = focus }: ArchitectureViewportProps) {
  const locale = useLocale();
  const helpId = useId();
  const surface = useRef<HTMLDivElement>(null);
  const world = { width, height };
  const camera = useArchitectureCamera(surface, world, focus, resetFocus);
  const { onPointerDown, onPointerMove, release, onClickCapture } = usePointerGestures(world, camera);
  const { view } = camera;
  const gap = dotGap(view.zoom);

  return (
    <div className="arch-viewport" style={{ "--arch-world-height": `${height}px` } as CSSProperties}>
      <ViewControls camera={camera} />
      <div ref={surface} className="arch-viewport__surface" role="group" tabIndex={0} aria-describedby={helpId}
        aria-label={text(locale, "Architecture map", "Architekturkarte")}
        style={{ backgroundSize: `${gap}px ${gap}px`, backgroundPosition: `${view.x}px ${view.y}px` }}
        onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={release} onPointerCancel={release}
        onPointerLeave={release} onClickCapture={onClickCapture} onDragStart={(event) => event.preventDefault()}
        onKeyDown={(event) => moveByKey(event, camera)} onFocus={(event) => revealFocused(event, camera)}
        onScroll={(event) => resetScroll(event.currentTarget)}>
        <div className="arch-viewport__world" style={{ width, height, transform: `translate(${view.x}px, ${view.y}px) scale(${view.zoom})` }}>
          {children}
        </div>
      </div>
      <span id={helpId} className="ds-visually-hidden">
        {text(locale, "Arrow keys move the view, plus and minus zoom, 0 fits everything.",
          "Pfeiltasten verschieben die Ansicht, Plus und Minus zoomen, 0 passt alles ein.")}
      </span>
    </div>
  );
}

function ViewControls({ camera: { view, min, zoomBy, setCamera } }: { camera: ArchitectureCamera }) {
  const locale = useLocale();
  return (
    <div className="arch-viewport__controls" role="group" aria-label={text(locale, "View controls", "Ansicht steuern")}>
      <ViewControl label={text(locale, "Zoom out", "Verkleinern")} disabled={view.zoom <= min}
        onClick={() => zoomBy(1 / ZOOM_STEP)}>−</ViewControl>
      <ViewControl label={text(locale, "Zoom in", "Vergrößern")} disabled={view.zoom >= MAX_ZOOM}
        onClick={() => zoomBy(ZOOM_STEP)}>+</ViewControl>
      <ViewControl label={text(locale, "Fit everything", "Alles einpassen")}
        onClick={() => setCamera("fit")}>{text(locale, "Fit", "Einpassen")}</ViewControl>
      <ViewControl label={text(locale, "Reset view", "Ansicht zurücksetzen")}
        onClick={() => setCamera("start")}>{text(locale, "Reset", "Zurücksetzen")}</ViewControl>
    </div>
  );
}

function ViewControl({ label, disabled = false, onClick, children }: {
  label: string;
  disabled?: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    // aria-disabled keeps the keyboard focus on the button at either end.
    <button type="button" className="arch-viewport__control" aria-label={label} title={label} aria-disabled={disabled || undefined}
      onClick={() => { if (!disabled) onClick(); }}>{children}</button>
  );
}
