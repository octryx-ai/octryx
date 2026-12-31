// The open edit of an earlier message, stored so that a page load never turns the edited text into a new message.

export type EditingMessage = {
  id: string;
  content: string;
  // The unsent text the edit took the place of; it returns when the edit is cancelled or sent.
  replacedDraft?: string;
};

const KEY_PREFIX = "octryx-chat-user-edit:";

// `owner` is "<user id>|<chat>"; before the user is known nothing is read or stored.
const storageKey = (owner: string) => (owner.startsWith("|") ? "" : KEY_PREFIX + owner);

export function readStoredEdit(owner: string): EditingMessage | null {
  const key = storageKey(owner);
  if (!key) return null;
  try {
    const stored = JSON.parse(window.localStorage.getItem(key) ?? "null") as Partial<EditingMessage> | null;
    if (typeof stored?.id !== "string" || !stored.id || typeof stored.content !== "string") return null;
    const { id, content, replacedDraft } = stored;
    return { id, content, replacedDraft: typeof replacedDraft === "string" ? replacedDraft : "" };
  } catch {
    return null;
  }
}

export function storeEdit(owner: string, edit: EditingMessage | null) {
  const key = storageKey(owner);
  if (!key) return;
  try {
    if (edit) window.localStorage.setItem(key, JSON.stringify(edit));
    else window.localStorage.removeItem(key);
  } catch {
    // Blocked or full storage: the edit lasts until the page closes.
  }
}
