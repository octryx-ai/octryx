// Opening and closing the compact area menu, and where the keyboard focus goes with it.
import { useCallback, useRef, type KeyboardEvent, type SyntheticEvent } from "react";
import { focusedElement, restoreFocus, useAreaShortcut } from "./areaMenuKeyboard";

export function useCompactMenuDisclosure(onClosed: () => void) {
  const menu = useRef<HTMLDetailsElement>(null);
  const summary = useRef<HTMLElement>(null);
  const search = useRef<HTMLInputElement>(null);
  const origin = useRef<HTMLElement | null>(null);
  const dismiss = useCallback(() => {
    if (menu.current) menu.current.open = false;
    restoreFocus(origin.current, summary.current);
    origin.current = null;
  }, []);
  const toggle = useCallback(() => {
    if (!menu.current) return;
    if (menu.current.open) return dismiss();
    origin.current = focusedElement();
    menu.current.open = true;
    search.current?.focus();
  }, [dismiss]);
  useAreaShortcut(summary, toggle);
  // The page that had the focus may be gone after the switch, so the focus goes to the menu button.
  const choose = (open: () => void) => {
    origin.current = null;
    dismiss();
    open();
  };
  const onToggle = (event: SyntheticEvent<HTMLDetailsElement>) => {
    if (event.currentTarget.open) return;
    onClosed();
    origin.current = null;
  };
  const onKeyDown = (event: KeyboardEvent<HTMLDetailsElement>) => {
    if (event.key !== "Escape" || !menu.current?.open) return;
    event.preventDefault();
    event.stopPropagation();
    dismiss();
  };
  return { menu, summary, search, choose, onToggle, onKeyDown };
}
