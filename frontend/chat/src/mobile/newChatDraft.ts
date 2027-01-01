// The unsent new chat, kept while the app is open: closing the sheet (also with the system back gesture) loses nothing.
// Its idempotency keys stay with it until the chat started, so a retry after a lost answer never starts a second chat.

export type NewChatDraft = {
  prompt: string;
  projectId: string;
  sending: boolean;
  // One key per Workspace and message text: another Workspace or an edited text is another request.
  keys: Map<string, string>;
};

let kept: NewChatDraft | null = null;

export function keptNewChatDraft(): NewChatDraft {
  kept ??= { prompt: "", projectId: "", sending: false, keys: new Map() };
  return kept;
}

export function openNewChatDraft(initialProjectId: string, projects: { id: string }[]): NewChatDraft {
  const draft = keptNewChatDraft();
  const stays = !!draft.prompt.trim() && projects.some((project) => project.id === draft.projectId);
  if (!stays) {
    // Only a message that had a Workspace is dropped with it; one written before the Workspaces loaded belongs to none.
    if (draft.prompt.trim() && draft.projectId && draft.projectId !== initialProjectId) {
      clearNewChatDraft();
      return openNewChatDraft(initialProjectId, projects);
    }
    draft.projectId = initialProjectId;
  }
  return draft;
}

export function writeNewChatPrompt(draft: NewChatDraft, prompt: string) {
  draft.prompt = prompt;
  // What is written next is another message; a send under way still needs its key if it fails.
  if (!prompt.trim() && !draft.sending) draft.keys.clear();
}

export function newChatKey(draft: NewChatDraft, projectId: string, prompt = draft.prompt): string {
  const request = JSON.stringify([projectId, prompt.trim()]);
  const existing = draft.keys.get(request);
  if (existing) return existing;
  const created = `m-new-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
  draft.keys.set(request, created);
  return created;
}

export function dropNewChatDraft(draft: NewChatDraft) {
  if (kept === draft) kept = null;
}

export function clearNewChatDraft() {
  kept = null;
}
