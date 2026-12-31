import { useEffect, useRef } from "react";

import { trappedIndex } from "../layout/SidePanel";

// Keyboard focus of the trace modal and drawer, with SidePanel's rules: focus moves in, Tab cycles inside, Escape
// closes and the opener gets focus back. Traces fold long content, so `summary` counts and folded controls do not.
const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), summary, [tabindex]:not([tabindex="-1"])';

function isShown(element: HTMLElement) {
  return element.checkVisibility ? element.checkVisibility() : element.getClientRects().length > 0;
}

function moveInside(event: KeyboardEvent, panel: HTMLElement) {
  const items = Array.from(panel.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(isShown);
  const next = trappedIndex(items.length, items.indexOf(document.activeElement as HTMLElement), event.shiftKey);
  event.preventDefault();
  (items[next] ?? panel).focus();
}

type Layers = {
  /** Dialogs laid over this one: they take Escape and Tab first. */
  over: string;
  /** Layers without dialog handling of their own: only Tab is left to them. */
  tabOver?: string;
};

/** Returns the ref of the dialog element (give it `tabIndex={-1}`). */
export function useTraceDialogFocus<T extends HTMLElement>(open: boolean, onClose: () => void, { over, tabOver }: Layers) {
  const panelRef = useRef<T | null>(null);
  const closeRef = useRef(onClose);
  closeRef.current = onClose;
  useEffect(() => {
    if (!open || typeof document === "undefined") return undefined;
    const opener = document.activeElement as HTMLElement | null;
    panelRef.current?.focus?.();
    const onKey = (event: KeyboardEvent) => {
      if (event.defaultPrevented || document.querySelector?.(over)) return;
      if (event.key === "Escape") {
        event.preventDefault();
        closeRef.current();
      } else if (event.key === "Tab" && panelRef.current && !(tabOver && document.querySelector?.(tabOver))) {
        moveInside(event, panelRef.current);
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      opener?.focus?.();
    };
  }, [open, over, tabOver]);
  return panelRef;
}
