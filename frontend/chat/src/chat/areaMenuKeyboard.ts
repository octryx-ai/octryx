// Keyboard and focus behaviour shared by the header's area switcher and the compact menu.
import { useEffect, type KeyboardEvent as ReactKeyboardEvent, type RefObject } from "react";

export const AREA_SHORTCUT_KEYS = "Control+K Meta+K";

export function focusedElement(): HTMLElement | null {
  const active = document.activeElement as HTMLElement | null;
  return active && active !== document.body ? active : null;
}

export function restoreFocus(origin: HTMLElement | null, fallback: HTMLElement | null) {
  (origin?.isConnected ? origin : fallback)?.focus();
}

// On a Mac, Ctrl+K deletes to the end of the line in text fields, so only Cmd+K counts there.
function isAreaShortcut(event: KeyboardEvent): boolean {
  if (event.defaultPrevented || event.isComposing || event.altKey || event.shiftKey) return false;
  if (event.key?.toLowerCase() !== "k") return false;
  return /Mac|iPhone|iPad|iPod/.test(navigator.platform)
    ? event.metaKey && !event.ctrlKey
    : event.ctrlKey && !event.metaKey;
}

/** Ctrl/Cmd+K for the menu whose trigger is on screen; the header and the compact bar are both mounted. */
export function useAreaShortcut(trigger: RefObject<HTMLElement>, onShortcut: () => void) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (!isAreaShortcut(event) || !trigger.current?.getClientRects().length) return;
      if (document.querySelector('[aria-modal="true"]')) return;
      event.preventDefault();
      onShortcut();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [trigger, onShortcut]);
}

/** Arrow keys move through the `data-area-item` entries; Enter in the search opens the first match. */
export function onAreaMenuKeyDown(event: ReactKeyboardEvent<HTMLElement>) {
  if (event.nativeEvent.isComposing) return;
  const items = Array.from(event.currentTarget.querySelectorAll<HTMLElement>("[data-area-item]"));
  const search = event.currentTarget.querySelector<HTMLInputElement>("input[type=search]");
  const searching = event.target === search;
  const index = items.indexOf(event.target as HTMLElement);
  if (!searching && index < 0) return;
  const last = items.length - 1;
  let next: number | null = null;
  if (event.key === "ArrowDown") next = index >= last ? 0 : index + 1;
  else if (event.key === "ArrowUp") next = index <= 0 ? last : index - 1;
  else if (!searching && event.key === "Home") next = 0;
  else if (!searching && event.key === "End") next = last;
  if (next !== null) {
    event.preventDefault();
    items[next]?.focus();
  } else if (searching && event.key === "Enter") {
    event.preventDefault();
    if (search?.value.trim()) items[0]?.click();
  } else if (!searching && event.key.length === 1 && event.key !== " " && !event.ctrlKey && !event.metaKey && !event.altKey) {
    // Not prevented: the typed character lands in the search.
    search?.focus();
  }
}
