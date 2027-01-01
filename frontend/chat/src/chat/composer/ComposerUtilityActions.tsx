import { useLocale } from "../../i18n/index";
import { AttachIcon, MentionIcon, VoiceInputIcon } from "../composerIcons";
import type { ComposerShellProps } from "../composerShellTypes";
import { composerCopy } from "./composerCopy";

export type ComposerUtilityActionsProps = Pick<
  ComposerShellProps,
  "composerDisabled" | "uploadingAttachments" | "fileInputRef" | "sttAvailable" | "sttListening" | "startSTT"
> & {
  insertComposerToken: (token: string) => void;
};

const ICON_BUTTON = "composer-action-button composer-action-button--icon composer-action-button--ghost";

// Attach / mention / voice: what a person does to the message itself, always visible next to send. Commands open by
// typing "/" or from the message settings. The drawing canvas is not an ordinary chat entry.
export function ComposerUtilityActions({
  composerDisabled,
  uploadingAttachments,
  fileInputRef,
  sttAvailable,
  sttListening,
  startSTT,
  insertComposerToken,
}: ComposerUtilityActionsProps) {
  const copy = composerCopy(useLocale());
  return (
    <div className="composer__utility-actions" role="group" aria-label={copy.actions}>
      <button
        type="button"
        className="composer-action-button composer-action-button--icon composer-action-button--ghost composer-action-button--attach"
        disabled={composerDisabled || uploadingAttachments}
        title={copy.attach}
        aria-label={copy.attach}
        onClick={() => fileInputRef.current?.click()}
      >
        <AttachIcon />
      </button>
      <button
        type="button"
        className="composer-action-button composer-action-button--icon composer-action-button--ghost"
        disabled={composerDisabled}
        title={copy.mention}
        aria-label={copy.mention}
        onClick={() => insertComposerToken("@")}
      >
        <MentionIcon />
      </button>
      {sttAvailable ? (
        <button
          type="button"
          className={`${ICON_BUTTON}${sttListening ? " composer-action-button--active" : ""}`}
          onClick={() => void startSTT()}
          title={sttListening ? copy.voiceStopHint : copy.voiceHint}
          aria-label={sttListening ? copy.voiceStop : copy.voice}
        >
          <VoiceInputIcon />
        </button>
      ) : null}
    </div>
  );
}
