import type { Dispatch, MutableRefObject, SetStateAction } from "react";
import { useEffect, useLayoutEffect, useRef } from "react";

import { buildComposerDraftKey } from "../features/shell/appHelpers";
import { takeComposerPrefill } from "../features/composer/composerPrefill";
import type { DraftAttachment } from "./useComposerInteractions.types";

type DraftLifecycle = {
  // null until the signed-in user is known; no draft is read or stored before that.
  userId: string | null;
  selectedSessionId: string | null;
  selectedProjectId: string;
  selectedRuntimeTargetId: string;
  selectedModeKey: string;
  composerValue: string;
  setComposerValue: Dispatch<SetStateAction<string>>;
  setDraftAttachments: Dispatch<SetStateAction<DraftAttachment[]>>;
  setComposerHistoryIndex: Dispatch<SetStateAction<number>>;
  composerNavigationDraftRef: MutableRefObject<string>;
  textareaRef: MutableRefObject<HTMLTextAreaElement | null>;
};

function useTextareaAutosize(textareaRef: DraftLifecycle["textareaRef"], composerValue: string) {
  useEffect(() => {
    if (!textareaRef.current) {
      return;
    }
    textareaRef.current.style.height = "0px";
    textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 240)}px`;
  }, [composerValue, textareaRef]);
}

function useStoredDraft(composerDraftKey: string, composerValue: string) {
  // The key the shown text belongs to; right after a change composerValue is still the previous key's text.
  const storedKey = useRef("");
  useEffect(() => {
    if (composerDraftKey && storedKey.current === composerDraftKey) window.localStorage.setItem(composerDraftKey, composerValue);
    storedKey.current = composerDraftKey;
  }, [composerDraftKey, composerValue]);
}

export function useComposerDraftLifecycle({
  userId,
  selectedSessionId,
  selectedProjectId,
  selectedRuntimeTargetId,
  selectedModeKey,
  composerValue,
  setComposerValue,
  setDraftAttachments,
  setComposerHistoryIndex,
  composerNavigationDraftRef,
  textareaRef,
}: DraftLifecycle) {
  const composerDraftKey = !userId ? "" : buildComposerDraftKey({
    userId,
    sessionId: selectedSessionId,
    projectId: selectedProjectId,
    runtimeTargetId: selectedRuntimeTargetId,
    modeKey: selectedModeKey,
  });

  // The key whose draft was last loaded into the composer.
  const loadedKey = useRef("");

  // Before paint, so no click or key press can send the previous context's draft into the new one.
  // The key changes with the user, the chat or a new chat's workspace; only then are text and attachments replaced.
  useLayoutEffect(() => {
    if (loadedKey.current === composerDraftKey) return;
    if (!composerDraftKey) {
      loadedKey.current = "";
      setComposerValue("");
      setDraftAttachments([]);
      return;
    }
    loadedKey.current = composerDraftKey;
    const handed = selectedSessionId ? "" : takeComposerPrefill(window.localStorage, selectedProjectId, Date.now(), userId ?? "");
    const savedDraft = window.localStorage.getItem(composerDraftKey) || handed;
    window.localStorage.setItem(composerDraftKey, savedDraft);
    setComposerValue(savedDraft);
    setDraftAttachments([]);
    setComposerHistoryIndex(-1);
    composerNavigationDraftRef.current = "";
  }, [
    composerDraftKey,
    userId,
    selectedProjectId,
    selectedSessionId,
    setComposerHistoryIndex,
    setComposerValue,
    setDraftAttachments,
    composerNavigationDraftRef,
  ]);

  useTextareaAutosize(textareaRef, composerValue);
  useStoredDraft(composerDraftKey, composerValue);

  return { composerDraftKey };
}
