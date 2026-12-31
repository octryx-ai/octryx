import { useEffect, useId, useRef, type KeyboardEvent, type ReactNode } from "react";
import { trappedIndex } from "../../layout/SidePanel";
import { WorkspaceGlyph } from "./WorkspaceGlyph";

const FOCUSABLE = "a[href], button:not([disabled]), summary";

// A compact sheet below the switch (from the bottom on a phone). Focus stays inside while it is open and then returns
// to the element that opened it.
export function WorkspaceHomeDialog({ title, subtitle, closeLabel, actions, onClose, children }: {
  title: string;
  subtitle?: string;
  closeLabel: string;
  actions?: ReactNode;
  onClose: () => void;
  children: ReactNode;
}) {
  const titleId = useId();
  const sheetRef = useRef<HTMLDivElement | null>(null);
  const closeRef = useRef(onClose);
  closeRef.current = onClose;

  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    sheetRef.current?.focus();
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      event.preventDefault();
      closeRef.current();
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      opener?.focus?.();
    };
  }, []);

  const onSheetKey = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key !== "Tab" || !sheetRef.current) return;
    const focusable = Array.from(sheetRef.current.querySelectorAll<HTMLElement>(FOCUSABLE));
    const next = trappedIndex(focusable.length, focusable.indexOf(document.activeElement as HTMLElement), event.shiftKey);
    if (next < 0) return;
    event.preventDefault();
    focusable[next].focus();
  };

  return (
    <div className="workspace-home__backdrop"
      onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <div ref={sheetRef} className="workspace-home__sheet" role="dialog" aria-modal="true" aria-labelledby={titleId}
        tabIndex={-1} data-testid="workspace-home" onKeyDown={onSheetKey}>
        <header className="workspace-home__header">
          <div className="workspace-home__heading">
            <h2 id={titleId}>{title}</h2>
            {subtitle ? <p>{subtitle}</p> : null}
          </div>
          {actions}
          <button type="button" className="workspace-home__icon-button" aria-label={closeLabel} title={closeLabel}
            data-testid="workspace-home-close" onClick={onClose}>
            <WorkspaceGlyph className="workspace-home__glyph" path="m4 4 8 8M12 4l-8 8" />
          </button>
        </header>
        {children}
      </div>
    </div>
  );
}
