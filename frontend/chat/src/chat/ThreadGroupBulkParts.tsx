import type { ThreadSummary } from "../chatThreadTypes";
import { text, useLocale } from "../i18n/index";
import type { GroupCheckState } from "./threadSelection";
import { ThreadCheckboxBox } from "./threadSidebarIcons";

export type ThreadGroupBanner =
  | { kind: "offer"; shown: number; total: number; label: string }
  | { kind: "scope"; selected: number; total: number; notLoaded: number; label: string };

/** Bulk-mode wiring of one group; absent outside bulk mode. */
export type ThreadGroupBulk = {
  checkState: GroupCheckState;
  isSelected: (threadId: string) => boolean;
  onToggleRow: (thread: ThreadSummary, shift: boolean) => void;
  onGroupCheck: () => void;
  banner: ThreadGroupBanner | null;
  onSelectScope: () => void;
  onClearScope: () => void;
};

export function GroupCheckbox({
  state,
  label,
  onChange,
}: {
  state: GroupCheckState;
  label: string;
  onChange: () => void;
}) {
  return (
    <label className="thread-card__checkbox thread-group__check" title={label}>
      <input
        type="checkbox"
        checked={state === "visible" || state === "scope"}
        ref={(input) => {
          if (input) {
            input.indeterminate = state === "some";
          }
        }}
        aria-label={label}
        onChange={onChange}
      />
      <ThreadCheckboxBox />
    </label>
  );
}

export function GroupBanner({
  banner,
  onSelectScope,
  onClearScope,
}: {
  banner: ThreadGroupBanner;
  onSelectScope: () => void;
  onClearScope: () => void;
}) {
  const locale = useLocale();
  if (banner.kind === "offer") {
    return (
      <div className="thread-group__banner" role="status">
        <span>
          {text(locale, "The", "Die")} <strong>{banner.shown}</strong>{" "}
          {text(locale, "shown are selected.", "angezeigten sind ausgewählt.")}
        </span>
        <button type="button" className="thread-group__banner-link" onClick={onSelectScope}>
          {text(locale, `Select all ${banner.total} ${banner.label}`, `Alle ${banner.total} Chats ${banner.label} auswählen`)}
        </button>
      </div>
    );
  }
  return (
    <div className="thread-group__banner" role="status">
      <span>
        {banner.selected === banner.total ? (
          <>
            {text(locale, "All", "Alle")} <strong>{banner.selected}</strong>
          </>
        ) : (
          <>
            <strong>{banner.selected}</strong> {text(locale, "of", "von")} {banner.total}
          </>
        )}{" "}
        {text(locale, `chats ${banner.label} are selected`, `Chats ${banner.label} sind ausgewählt`)}
        {banner.notLoaded
          ? text(locale, ` — ${banner.notLoaded} of them not loaded yet`, ` — ${banner.notLoaded} davon noch nicht geladen`)
          : ""}.
      </span>
      <button type="button" className="thread-group__banner-link" onClick={onClearScope}>
        {text(locale, "Clear", "Aufheben")}
      </button>
    </div>
  );
}
