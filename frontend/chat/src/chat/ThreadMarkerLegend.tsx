import { useEffect, useRef, type RefObject } from "react";
import { createPortal } from "react-dom";

import { text, useLocale } from "../i18n/index";
import { PinIcon } from "./ChatShellIcons";
import { ThreadStatusIcon } from "./ThreadStatusIcon";
import { THREAD_STATUS_KINDS } from "./threadStatus";
import { threadStatusHint, threadStatusLabel } from "./threadStatusText";
import { LaptopIcon } from "./threadSidebarIcons";

/** A press outside the popover and its trigger closes it; so does Esc, which returns the focus to the trigger. */
function useLegendDismiss(
  popoverRef: RefObject<HTMLElement | null>,
  anchorRef: RefObject<HTMLElement | null>,
  onClose: () => void,
) {
  useEffect(() => {
    const onPointer = (event: MouseEvent) => {
      const target = event.target as Node;
      if (!popoverRef.current?.contains(target) && !anchorRef.current?.contains(target)) {
        onClose();
      }
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
        anchorRef.current?.focus();
      }
    };
    window.addEventListener("mousedown", onPointer);
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("mousedown", onPointer);
      window.removeEventListener("keydown", onKey);
    };
  }, [popoverRef, anchorRef, onClose]);
}

/** The ⓘ popover: what every row marker means (generated from THREAD_STATUS_KINDS). */
export function ThreadMarkerLegend({
  anchorRef,
  onClose,
}: {
  anchorRef: RefObject<HTMLElement | null>;
  onClose: () => void;
}) {
  const locale = useLocale();
  const title = text(locale, "Row markers", "Zeilensymbole");
  const popoverRef = useRef<HTMLDivElement>(null);
  const anchor = anchorRef.current?.getBoundingClientRect();

  useLegendDismiss(popoverRef, anchorRef, onClose);

  return createPortal(
    <div
      ref={popoverRef}
      className="thread-legend"
      role="dialog"
      aria-label={title}
      style={anchor ? { top: anchor.bottom + 6, left: Math.max(8, anchor.left - 8) } : undefined}
    >
      <h3>{title}</h3>
      <ul>
        {THREAD_STATUS_KINDS.map((kind) => (
          <li key={kind}>
            <span className={`thread-status thread-status--${kind}`} aria-hidden="true">
              <ThreadStatusIcon kind={kind} />
            </span>
            <span>
              {threadStatusLabel(kind, locale)}
              <small>{threadStatusHint(kind, locale)}</small>
            </span>
          </li>
        ))}
        <li>
          <span className="thread-card__device thread-card__device--icon" aria-hidden="true">
            <LaptopIcon />
          </span>
          <span>
            {text(locale, "Device run", "Lauf auf einem Gerät")}
            <small>{text(locale, "Runs on one of your devices (Run on).", "Läuft auf einem eigenen Gerät (Ausführen auf).")}</small>
          </span>
        </li>
        <li>
          <span className="thread-card__pin" aria-hidden="true">
            <PinIcon />
          </span>
          <span>{text(locale, "Pinned", "Angeheftet")}</span>
        </li>
      </ul>
    </div>,
    document.body,
  );
}
