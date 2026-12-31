// Unsent attachments and the message being edited, kept per user and chat (or per workspace for a new chat).
import { useEffect, useMemo, useRef, useState, type Dispatch, type SetStateAction } from "react";

import { readStoredEdit, storeEdit, type EditingMessage } from "./storedMessageEdit";
import type { DraftAttachment } from "./useComposerInteractions.types";

type ComposerDraft = {
  draftAttachments: DraftAttachment[];
  editingMessage: EditingMessage | null;
};
type ComposerDrafts = Record<string, ComposerDraft>;

const EMPTY: ComposerDraft = { draftAttachments: [], editingMessage: null };

// `initial` is what the chat starts from until something of it changes on this page.
function fieldSetter<K extends keyof ComposerDraft>(
  setDrafts: Dispatch<SetStateAction<ComposerDrafts>>,
  owner: string,
  initial: ComposerDraft,
  field: K,
): Dispatch<SetStateAction<ComposerDraft[K]>> {
  return (action) => setDrafts((drafts) => {
    const before = drafts[owner] ?? initial;
    const value = typeof action === "function"
      ? (action as (current: ComposerDraft[K]) => ComposerDraft[K])(before[field])
      : action;
    return before[field] === value ? drafts : { ...drafts, [owner]: { ...before, [field]: value } };
  });
}

// Read once per chat, so the restored edit stays the same object for a send that compares it.
function useInitialDrafts() {
  const initials = useRef(new Map<string, ComposerDraft>()).current;
  return (owner: string): ComposerDraft => {
    const known = initials.get(owner);
    if (known) return known;
    const editingMessage = readStoredEdit(owner);
    const initial = editingMessage ? { ...EMPTY, editingMessage } : EMPTY;
    initials.set(owner, initial);
    return initial;
  };
}

// Stores only edits that changed on this page: another tab may have its own edit open in another chat.
function useStoredEdits(drafts: ComposerDrafts, initialOf: (owner: string) => ComposerDraft) {
  const stored = useRef<ComposerDrafts>({});
  useEffect(() => {
    if (stored.current === drafts) return;
    for (const [owner, draft] of Object.entries(drafts)) {
      const before = stored.current[owner] ?? initialOf(owner);
      if (before.editingMessage !== draft.editingMessage) storeEdit(owner, draft.editingMessage);
    }
    stored.current = drafts;
  });
}

// The setters keep writing to the chat of the render they came from, so a late answer never changes another chat.
export function useScopedComposerDraft(userId: string | undefined, scope: string) {
  const [drafts, setDrafts] = useState<ComposerDrafts>({});
  const initialOf = useInitialDrafts();
  const owner = `${userId ?? ""}|${scope}`;
  const initial = initialOf(owner);
  useStoredEdits(drafts, initialOf);
  const hiddenFiles = Object.entries(drafts).some(([key, value]) =>
    key !== owner && key.startsWith((userId ?? "") + "|") && value.draftAttachments.length > 0);
  useEffect(() => {
    if (!hiddenFiles) return;
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = true;
    };
    window.addEventListener?.("beforeunload", warn);
    return () => window.removeEventListener?.("beforeunload", warn);
  }, [hiddenFiles]);
  const setters = useMemo(() => ({
    setDraftAttachments: fieldSetter(setDrafts, owner, initial, "draftAttachments"),
    setEditingMessage: fieldSetter(setDrafts, owner, initial, "editingMessage"),
  }), [owner, initial]);
  const { draftAttachments, editingMessage } = drafts[owner] ?? initial;
  return { draftAttachments, editingMessage, ...setters };
}
