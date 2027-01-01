// Focus of a modal sheet: enters the panel, Tab stays inside, Escape closes, and the opener gets focus back.
import { useEffect, useRef } from "react";

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), summary, [tabindex]:not([tabindex="-1"])';

// Wraps at both ends and brings focus back from the sheet itself or from outside it.
function keepTabInside(event: KeyboardEvent, panel: HTMLElement) {
  const items = Array.from(panel.querySelectorAll<HTMLElement>(FOCUSABLE));
  const index = items.indexOf(document.activeElement as HTMLElement);
  if (index !== -1 && index !== (event.shiftKey ? 0 : items.length - 1)) return;
  event.preventDefault();
  items[event.shiftKey ? items.length - 1 : 0]?.focus();
}

/** Returns the ref of the panel (give it `tabIndex={-1}`). `keySource`: where key presses are heard. */
export function useSheetFocus(onClose: () => void, keySource: "window" | "document" = "window") {
  const panel = useRef<HTMLDivElement | null>(null);
  const close = useRef(onClose);
  close.current = onClose;
  // Runs once: callers pass a new onClose on every render, which must not move focus again.
  useEffect(() => {
    const target: EventTarget =keySource === "window" ? window : document;
    const opener = document.activeElement as HTMLElement | null;
    const onKey = (event: Event) => {
      const key = event as KeyboardEvent;
      if (key.key === "Escape") close.current();
      else if (key.key === "Tab" && panel.current) keepTabInside(key, panel.current);
    };
    target.addEventListener("keydown", onKey);
    panel.current?.focus();
    return () => {
      target.removeEventListener("keydown", onKey);
      if (opener?.isConnected) opener.focus();
    };
  }, [keySource]);
  return panel;
}
