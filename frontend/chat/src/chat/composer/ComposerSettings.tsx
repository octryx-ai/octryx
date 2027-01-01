import type { KeyboardEvent, ReactNode, RefObject } from "react";

import { useLocale } from "../../i18n/index";
import { OptionsIcon, SlashCommandIcon } from "../composerIcons";
import { composerCopy } from "./composerCopy";
import { choiceCopy } from "./composerChoiceCopy";
import type { SettingsSummary } from "./composerSettingsSummary";

const PANEL_ID = "composer-settings-panel";

// Escape folds the settings, unless a list inside them is open: that one closes first.
function closeOnEscape(onClose: () => void) {
  return (event: KeyboardEvent<HTMLElement>) => {
    if (event.key !== "Escape") return;
    if (event.currentTarget.querySelector('[aria-haspopup="listbox"][aria-expanded="true"]')) return;
    event.stopPropagation();
    onClose();
  };
}

/** The folded settings: one control that says where and how the next message runs, and opens every choice. */
export function ComposerSettingsTrigger({ summary, open, onToggle, buttonRef }: {
  summary: SettingsSummary;
  open: boolean;
  onToggle: () => void;
  buttonRef: RefObject<HTMLButtonElement>;
}) {
  const copy = choiceCopy(useLocale());
  return (
    <button
      ref={buttonRef}
      type="button"
      className={`composer-settings__trigger${summary.attention ? " composer-settings__trigger--attention" : ""}`}
      data-testid="composer-settings-summary"
      aria-expanded={open}
      aria-controls={PANEL_ID}
      title={summary.title}
      onClick={onToggle}
    >
      <OptionsIcon />
      <span className="ds-visually-hidden">{copy.settings}: </span>
      <span className="composer-settings__place">{summary.place}</span>
      <span className="composer-settings__details">{`· ${summary.details.join(" · ")}`}</span>
      <span className="composer-settings__chevron" aria-hidden="true" />
    </button>
  );
}

/** The panel stays in the page while folded, so the trigger always points at it. */
export function ComposerSettingsPanel({ open, attention, onClose, onInsertCommand, composerDisabled, children }: {
  open: boolean;
  attention: string | null;
  onClose: () => void;
  onInsertCommand: () => void;
  composerDisabled: boolean;
  children: ReactNode;
}) {
  const locale = useLocale();
  return (
    <>
      {attention && !open ? (
        <p className="composer-settings__attention" role="status" data-testid="composer-settings-attention">{attention}</p>
      ) : null}
      <div
        id={PANEL_ID}
        className="composer-settings__panel"
        role="group"
        aria-label={choiceCopy(locale).settings}
        hidden={!open}
        onKeyDown={closeOnEscape(onClose)}
      >
        {children}
        {open ? (
          <button type="button" className="composer-action-button composer-action-button--ghost composer-settings__command"
            disabled={composerDisabled} onClick={onInsertCommand}>
            <SlashCommandIcon />
            <span>{composerCopy(locale).insertCommand}</span>
          </button>
        ) : null}
      </div>
    </>
  );
}
