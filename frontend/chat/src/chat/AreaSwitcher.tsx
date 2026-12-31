import { useShortcuts } from "./useShortcuts";
// "All areas" in the header: every destination the role is offered, searchable in both languages.
import { useCallback, useEffect, useId, useRef, useState, type RefObject } from "react";
import { text, useLocale } from "../i18n/index";
import { searchDestinations } from "./areaDirectory";
import { AREA_ICONS } from "./areaIconMap";
import { AREA_SHORTCUT_KEYS, focusedElement, onAreaMenuKeyDown, restoreFocus, useAreaShortcut } from "./areaMenuKeyboard";
import type { WorkspaceDestination } from "./workspaceDestinations";
import "./area-switcher.css";

type AreaSwitcherProps = {
  destinations: WorkspaceDestination[];
  current?: WorkspaceDestination;
  onOpen: (item: WorkspaceDestination) => void;
};

function AreaSwitcherPanel({ id, destinations, current, onOpen, choose }: AreaSwitcherProps & {
  id: string; choose: (open: () => void) => void;
}) {
  const locale = useLocale();
  const [query, setQuery] = useState("");
  const search = useRef<HTMLInputElement>(null);
  useEffect(() => { search.current?.focus(); }, []);
  const matches = searchDestinations(destinations, query);
  const shortcuts = useShortcuts(query, { areas: matches, activeArea: current?.area });
  const searchLabel = text(locale, "Search areas and pages", "Bereiche und Seiten suchen");
  return (
    <div id={id} className="area-switcher__panel" role="dialog" aria-label={text(locale, "All areas", "Alle Bereiche")}
      onKeyDown={onAreaMenuKeyDown}>
      <input ref={search} type="search" className="area-switcher__search" aria-label={searchLabel} placeholder={searchLabel}
        autoComplete="off" value={query} onChange={(event) => setQuery(event.target.value)} />
      <div className="area-switcher__list">
        {matches.map((item) => {
          const Icon = AREA_ICONS[item.area];
          return (
            <button key={item.area} type="button" className="area-switcher__item" data-area-item=""
              data-testid={`area-switcher-${item.area}`} aria-current={item.area === current?.area ? "page" : undefined}
              onClick={() => choose(() => onOpen(item))}>
              <Icon />
              <span>{item.label}</span>
            </button>
          );
        })}
        {shortcuts.items(choose)}
      </div>
      <div role="status" className="area-switcher__status">
        {matches.length || shortcuts.count ? "" : text(locale, "No matching areas or pages", "Keine passenden Bereiche oder Seiten")}
      </div>
    </div>
  );
}

// A click or focus outside only closes the menu; Escape also gives the focus back.
function useCloseOnLeave({ open, root, setOpen, dismiss }: {
  open: boolean;
  root: RefObject<HTMLDivElement>;
  setOpen: (open: boolean) => void;
  dismiss: () => void;
}) {
  useEffect(() => {
    if (!open) return undefined;
    const onOutside = (event: Event) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    const onEscape = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.isComposing) return;
      // Only this menu closes, not the help panel beside it.
      event.stopPropagation();
      dismiss();
    };
    document.addEventListener("pointerdown", onOutside);
    document.addEventListener("focusin", onOutside);
    document.addEventListener("keydown", onEscape, true);
    return () => {
      document.removeEventListener("pointerdown", onOutside);
      document.removeEventListener("focusin", onOutside);
      document.removeEventListener("keydown", onEscape, true);
    };
  }, [open, root, setOpen, dismiss]);
}

export function AreaSwitcher({ destinations, current, onOpen }: AreaSwitcherProps) {
  const locale = useLocale();
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const origin = useRef<HTMLElement | null>(null);
  const panelId = useId();
  const dismiss = useCallback(() => {
    setOpen(false);
    restoreFocus(origin.current, trigger.current);
  }, []);
  const toggle = useCallback(() => {
    if (open) return dismiss();
    origin.current = focusedElement();
    setOpen(true);
  }, [open, dismiss]);
  useAreaShortcut(trigger, toggle);
  // The page that had the focus may be gone after the switch, so the focus goes to the trigger.
  const choose = (openTarget: () => void) => {
    setOpen(false);
    trigger.current?.focus();
    openTarget();
  };

  useCloseOnLeave({ open, root, setOpen, dismiss });

  const label = text(locale, "All areas", "Alle Bereiche");
  return (
    <div ref={root} className="area-switcher">
      <button ref={trigger} type="button" className={`area-rail__btn area-switcher__trigger${open ? " is-open" : ""}`}
        data-testid="area-switcher" data-tooltip={`${label} (Ctrl/⌘ K)`} aria-label={label} aria-haspopup="dialog"
        aria-expanded={open} aria-controls={open ? panelId : undefined} aria-keyshortcuts={AREA_SHORTCUT_KEYS} onClick={toggle}>
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z" />
        </svg>
        <span className="area-switcher__label">{label}</span>
      </button>
      {open ? (
        <AreaSwitcherPanel id={panelId} destinations={destinations} current={current} onOpen={onOpen} choose={choose} />
      ) : null}
    </div>
  );
}
