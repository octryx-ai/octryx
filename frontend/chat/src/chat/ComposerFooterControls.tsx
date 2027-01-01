import { useRef, useState } from "react";

import { useLocale } from "../i18n/index";
import { ComposerSettingsPanel, ComposerSettingsTrigger } from "./composer/ComposerSettings";
import { composerCopy } from "./composer/composerCopy";
import { useComposerFooterParts } from "./composerFooterParts";
import type { ComposerFooterControlsProps } from "./composerFooterTypes";

// Attach, mention, voice and send/stop stay visible at every width; workflow, model, thinking and run location fold
// into one line that names the current choice. On a phone that line gets its own row.
export function ComposerFooterControls(props: ComposerFooterControlsProps) {
  // The disclosure stays open across a layout switch, so its state lives here.
  const [settingsOpen, setSettingsOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const { summary, settings, insertToken, messageActions, submitButton } = useComposerFooterParts(props, settingsOpen);
  const copy = composerCopy(useLocale());
  const phone = props.layoutMode === "phone";

  const closeSettings = () => {
    setSettingsOpen(false);
    triggerRef.current?.focus();
  };
  // The command goes into the message, which takes the focus.
  const insertCommand = () => {
    setSettingsOpen(false);
    insertToken("/");
  };
  const trigger = (
    <ComposerSettingsTrigger summary={summary} open={settingsOpen} buttonRef={triggerRef}
      onToggle={() => setSettingsOpen((current) => !current)} />
  );
  // The audit lock sits in the chat header and the keyboard hints in the chat help; only a live state shows here.
  const liveStates = [
    props.ttsEnabled && !phone ? copy.voiceEnabled : "",
    props.selectedSessionIsRunning ? copy.runActive : "",
  ].filter(Boolean);

  return (
    <div className={`composer__footer${phone ? " composer__footer--compact" : ""}`}>
      <div className="composer__controls-shell">
        <div className="composer__toolbar composer__toolbar--primary">
          {messageActions}
          {phone ? null : trigger}
          {submitButton}
        </div>
        {phone ? trigger : null}
        <ComposerSettingsPanel open={settingsOpen} attention={summary.attention} onClose={closeSettings}
          onInsertCommand={insertCommand} composerDisabled={props.composerDisabled}>
          {settings}
        </ComposerSettingsPanel>
        {liveStates.length > 0 ? (
          <div className="composer__hint-row" aria-hidden="true">
            <div className="composer__hint-group composer__hint-group--status">
              <span className="composer__hint-text">{liveStates.join(" · ")}</span>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
