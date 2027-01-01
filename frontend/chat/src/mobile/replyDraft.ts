// The unsent reply of each chat, kept while the app is open: leaving a chat loses neither the text nor its idempotency
// key, so a retry after a lost answer is the same request. A send belongs to the chat, not to the page that started it.

import { useSyncExternalStore } from "react";

export type ReplyDraft = {
  sessionId: string;
  text: string;
  sending: boolean;
  // One key per message text; an edited text is another message.
  keys: Map<string, string>;
  listeners: Set<() => void>;
  subscribe: (listener: () => void) => () => void;
};

const kept = new Map<string, ReplyDraft>();

export function keptReplyDraft(sessionId: string): ReplyDraft {
  const existing = kept.get(sessionId);
  if (existing) return existing;
  const listeners = new Set<() => void>();
  const created: ReplyDraft = {
    sessionId, text: "", sending: false, keys: new Map(), listeners,
    subscribe: (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
  kept.set(sessionId, created);
  return created;
}

function announce(reply: ReplyDraft) {
  reply.listeners.forEach((listener) => listener());
}

export function writeReply(reply: ReplyDraft, text: string) {
  reply.text = text;
  // Emptied: what is written next is another message. A send under way still needs its key if it fails.
  if (!text.trim() && !reply.sending) reply.keys.clear();
  announce(reply);
}

/** False while a reply of this chat is under way; claimed at once, so a second tap before the next render sees it. */
export function claimReply(reply: ReplyDraft): boolean {
  if (reply.sending) return false;
  reply.sending = true;
  announce(reply);
  return true;
}

export function replyKey(reply: ReplyDraft, prompt: string): string {
  const existing = reply.keys.get(prompt);
  if (existing) return existing;
  const created = `m-${reply.sessionId}-${Date.now().toString(36)}${Math.random().toString(36).slice(2, 7)}`;
  reply.keys.set(prompt, created);
  return created;
}

/** The message arrived: its text goes, a newer one stays. */
export function replyDelivered(reply: ReplyDraft, prompt: string) {
  reply.keys.clear();
  if (reply.text.trim() === prompt) reply.text = "";
  announce(reply);
}

export function releaseReply(reply: ReplyDraft) {
  reply.sending = false;
  announce(reply);
}

export function clearReplyDrafts() {
  kept.clear();
}

export function useReplyDraft(sessionId: string) {
  const reply = keptReplyDraft(sessionId);
  const draft = useSyncExternalStore(reply.subscribe, () => reply.text);
  const busy = useSyncExternalStore(reply.subscribe, () => reply.sending);
  return { draft, busy, setDraft: (text: string) => writeReply(reply, text) };
}
