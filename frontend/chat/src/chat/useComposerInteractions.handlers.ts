import { getLocale, text } from "../i18n/index";
import type {
  ComposerInteractionHandlers,
  UseComposerInteractionsArgs,
} from "./useComposerInteractions.types";
import { createComposerKeyDownHandler } from "./useComposerInteractions.keys";
import { createComposerRoutingHandlers } from "./useComposerInteractions.routing";
import { createComposerUploadHandlers } from "./useComposerInteractions.upload";

/** Typing: the text itself, and the "/" and "@" menus it opens or closes. */
function createComposerChangeHandler({
  setComposerValue,
  setAtMention,
  setSlashCommand,
}: Pick<UseComposerInteractionsArgs, "setComposerValue" | "setAtMention" | "setSlashCommand">) {
  return (value: string) => {
    setComposerValue(value);
    if (value.startsWith("/") && !value.includes(" ")) {
      setSlashCommand({ open: true, query: value.slice(1).toLowerCase() });
    } else {
      setSlashCommand({ open: false, query: "" });
    }

    const atIdx = value.lastIndexOf("@");
    if (atIdx !== -1) {
      const afterAt = value.slice(atIdx + 1);
      if (!afterAt.includes(" ")) {
        setAtMention({
          open: true,
          query: afterAt.toLowerCase(),
          startPos: atIdx,
        });
        return;
      }
    }
    setAtMention((prev) =>
      prev.open ? { open: false, query: "", startPos: -1 } : prev,
    );
  };
}

/** Bringing an earlier message back into the composer: to reuse it, to edit it, or to stop editing it. */
function createStoredMessageHandlers({
  setComposerValue,
  composerDraftKey,
  textareaRef,
  composerValue,
  editingMessage,
  setEditingMessage,
}: UseComposerInteractionsArgs) {
  const showText = (value: string) => {
    setComposerValue(value);
    window.localStorage.setItem(composerDraftKey, value);
    textareaRef.current?.focus();
  };

  const handleReuseMessage = (content: string) => {
    const unsent = composerValue.trim();
    if (unsent && unsent !== content.trim() && !window.confirm(text(getLocale(),
      "Replace the unsent text in the message box?", "Den nicht gesendeten Text im Nachrichtenfeld ersetzen?"))) return false;
    showText(content);
    return true;
  };

  const handleEditMessage = (messageId: string, content: string) => {
    // From one edit to another the composer holds the first edit's text; the person's own draft is the one kept.
    const replacedDraft = editingMessage ? editingMessage.replacedDraft : composerValue;
    setEditingMessage({ id: messageId, content, replacedDraft });
    showText(content);
  };

  const handleCancelEditMessage = () => {
    if (!editingMessage) return;
    setEditingMessage(null);
    showText(editingMessage.replacedDraft ?? "");
  };

  return { handleReuseMessage, handleEditMessage, handleCancelEditMessage };
}

export function createComposerInteractionHandlers(
  args: UseComposerInteractionsArgs,
): ComposerInteractionHandlers {
  const { uploadDraftFiles, removeDraftAttachment } = createComposerUploadHandlers(args);
  const {
    handleSelectAtAgent,
    handleAgentGroupChange,
    handleAgentSelection,
  } = createComposerRoutingHandlers(args);

  return {
    uploadDraftFiles,
    removeDraftAttachment,
    handleComposerChange: createComposerChangeHandler(args),
    handleSelectAtAgent,
    handleAgentGroupChange,
    handleAgentSelection,
    handleComposerKeyDown: createComposerKeyDownHandler(args),
    ...createStoredMessageHandlers(args),
  };
}
