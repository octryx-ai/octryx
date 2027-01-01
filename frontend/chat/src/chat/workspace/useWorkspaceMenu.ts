import { useEffect, useRef, useState, type KeyboardEvent as ReactKeyboardEvent, type RefObject } from "react";

const itemsOf = (menu: HTMLElement | null) =>
  Array.from(menu?.querySelectorAll<HTMLElement>("[role=menuitemradio]") ?? []);
const linksOf = (group: HTMLElement | null) => Array.from(group?.querySelectorAll<HTMLElement>("a[href]") ?? []);

function currentItem(menu: HTMLElement | null): HTMLElement | undefined {
  const items = itemsOf(menu);
  return items.find((item) => item.getAttribute("aria-checked") === "true") ?? items[0];
}

// Where a key moves the focus in the menu (it wraps around), or null for a key that does not move it.
function nextIndex(key: string, index: number, last: number): number | null {
  if (key === "ArrowDown") return index >= last ? 0 : index + 1;
  if (key === "ArrowUp") return index <= 0 ? last : index - 1;
  if (key === "Home") return 0;
  return key === "End" ? last : null;
}

const isTyped = (event: ReactKeyboardEvent) =>
  event.key.length === 1 && event.key !== " " && !event.ctrlKey && !event.metaKey && !event.altKey;

// While the menu is open: focus starts at the current item, Escape and a click outside close it.
function useOpenMenu({ open, setOpen, rootRef, buttonRef, menuRef }: {
  open: boolean;
  setOpen: (open: boolean) => void;
  rootRef: RefObject<HTMLElement>;
  buttonRef: RefObject<HTMLElement>;
  menuRef: RefObject<HTMLElement>;
}) {
  useEffect(() => {
    if (!open) return undefined;
    currentItem(menuRef.current)?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.stopPropagation();
      setOpen(false);
      buttonRef.current?.focus();
    };
    const onPointer = (event: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(event.target as Node)) setOpen(false);
    };
    window.addEventListener("keydown", onKey, true);
    window.addEventListener("mousedown", onPointer);
    return () => {
      window.removeEventListener("keydown", onKey, true);
      window.removeEventListener("mousedown", onPointer);
    };
  }, [open, setOpen, rootRef, buttonRef, menuRef]);
}

// Focus enters the menu at the current item and returns to the button when a key or a choice closes it; a click
// outside leaves focus where the click put it. Tab goes from the menu to the recent conversations, then closes.
export function useWorkspaceMenu() {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement | null>(null);
  const buttonRef = useRef<HTMLButtonElement | null>(null);
  const menuRef = useRef<HTMLDivElement | null>(null);
  const searchRef = useRef<HTMLInputElement | null>(null);
  const recentRef = useRef<HTMLDivElement | null>(null);
  const close = () => {
    setOpen(false);
    buttonRef.current?.focus();
  };

  useOpenMenu({ open, setOpen, rootRef, buttonRef, menuRef });

  const onTab = (event: ReactKeyboardEvent) => {
    const link = event.shiftKey ? undefined : linksOf(recentRef.current)[0];
    // Not prevented: Tab moves on from the button.
    if (!link) return close();
    event.preventDefault();
    link.focus();
  };

  const onMenuKeyDown = (event: ReactKeyboardEvent) => {
    if (event.key === "Tab") return onTab(event);
    const items = itemsOf(menuRef.current);
    const next = nextIndex(event.key, items.indexOf(document.activeElement as HTMLElement), items.length - 1);
    if (next === null) {
      // Not prevented: the typed character lands in the search.
      if (isTyped(event)) searchRef.current?.focus();
      return;
    }
    event.preventDefault();
    items[next]?.focus();
  };

  const onSearchKeyDown = (event: ReactKeyboardEvent) => {
    if (event.nativeEvent.isComposing) return;
    if (event.key === "Tab") return onTab(event);
    if (!["ArrowDown", "ArrowUp", "Enter"].includes(event.key)) return;
    event.preventDefault();
    const items = itemsOf(menuRef.current);
    if (event.key === "ArrowDown") items[0]?.focus();
    else if (event.key === "ArrowUp") items[items.length - 1]?.focus();
    else if (items.length === 1) items[0].click();
  };

  const onRecentKeyDown = (event: ReactKeyboardEvent) => {
    const links = linksOf(recentRef.current);
    const index = links.indexOf(document.activeElement as HTMLElement);
    const back = event.key === "ArrowUp" || (event.key === "Tab" && event.shiftKey);
    if (!back && event.key !== "ArrowDown" && event.key !== "Tab") return;
    if (event.key === "Tab" && !back && index >= links.length - 1) return close();
    event.preventDefault();
    if (back && index <= 0) (currentItem(menuRef.current) ?? searchRef.current)?.focus();
    else links[Math.min(index + (back ? -1 : 1), links.length - 1)]?.focus();
  };
  return {
    open, setOpen, close, rootRef, buttonRef, menuRef, searchRef, recentRef, onMenuKeyDown, onSearchKeyDown, onRecentKeyDown,
  };
}
