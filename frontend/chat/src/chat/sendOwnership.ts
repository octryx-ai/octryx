function chatOfAddress(): string {
  const params = new URLSearchParams(window.location?.search ?? "");
  const sessionId = params.get("session_id");
  if (sessionId) return `session:${sessionId}`;
  return params.get("new") ? `new:${params.get("project_id") ?? ""}` : "";
}

/** The chat the address opens now (null: a new chat); an address that names none keeps the chat that was shown. */
export function openChatId(shownId: string | null | undefined): string | null {
  const named = chatOfAddress();
  if (!named) return shownId ?? null;
  return named.startsWith("session:") ? named.slice("session:".length) : null;
}

// A switch writes the address first and the chat follows once loaded, so an address that now names another chat
// already ends ownership.
export function trackSendOwnership(sessionId: string | null | undefined, ownsDraft?: () => boolean): () => boolean {
  const startedAt = chatOfAddress();
  return () => {
    if (ownsDraft?.() === false) return false;
    const named = chatOfAddress();
    return !named || named === startedAt || named === `session:${sessionId ?? ""}`;
  };
}
