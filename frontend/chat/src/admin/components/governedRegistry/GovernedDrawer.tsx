import { text, useLocale } from "../../../i18n/index";
import { usePanelKeyboard } from "../../../layout/SidePanel";
import { useRef, type CSSProperties, type ReactNode } from "react";

// Right-side drawer of the governed admin editors (design guide §9.11): backdrop click and ESC
// close it; width by variant.
const WIDTHS = { edit: "28rem", gate: "32rem", detail: "38rem" } as const;

type Props = {
  title: string;
  eyebrow: string;
  variant: keyof typeof WIDTHS;
  onClose: () => void;
  footer?: ReactNode;
  children: ReactNode;
};

export function GovernedDrawer({ title, eyebrow, variant, onClose, footer, children }: Props) {
  const locale = useLocale();
  const startedOutside = useRef(false);
  const { sheetRef, onSheetKey } = usePanelKeyboard<HTMLElement>(onClose);
  return (
    <div className="ws-drawer__backdrop" onMouseDownCapture={(event) => {
      startedOutside.current = event.target === event.currentTarget;
      if (startedOutside.current) event.preventDefault();
    }} onClick={(event) => {
      if (startedOutside.current && event.target === event.currentTarget) onClose();
      startedOutside.current = false;
    }}>
      <aside
        className="ws-drawer"
        style={{ "--ws-drawer-width": WIDTHS[variant] } as CSSProperties}
        ref={sheetRef} tabIndex={-1} onKeyDown={onSheetKey}
        role="dialog" aria-modal="true"
        aria-label={title}
      >
        <header className="ws-drawer__header">
          <div>
            <div className="ws-eyebrow">{eyebrow}</div>
            <div className="ws-bar__name">{title}</div>
          </div>
          <button type="button" className="ws-drawer__close" onClick={onClose} aria-label={text(locale, "Close", "Schliessen")}>
            ✕
          </button>
        </header>
        <div className="ws-drawer__body">{children}</div>
        {footer ? <footer className="ws-drawer__footer">{footer}</footer> : null}
      </aside>
    </div>
  );
}

const STATES = new Map([
  ["draft", { tone: "inactive", de: "Entwurf" }],
  ["in_review", { tone: "warning", de: "In Prüfung" }],
  ["published", { tone: "active", de: "Veröffentlicht" }],
  ["retired", { tone: "inactive", de: "Zurückgezogen" }],
]);

export function RevisionStateBadge({ state }: { state: string }) {
  const locale = useLocale();
  const presentation = STATES.get(state);
  const label = locale === "de" && presentation ? presentation.de : state.replace("_", " ");
  return <span className={`admin-panel__badge admin-panel__badge--${presentation?.tone ?? "inactive"}`}>{label}</span>;
}
