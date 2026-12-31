// Browser storage of the composer per signed-in user, so a shared browser never shows another person's unsent text or prompts.
const HISTORY_KEY = "octryx-chat-composer-history";

// "" until the user is known: nothing may be read or stored then.
export function composerHistoryKey(userId: string | null | undefined): string {
  return userId ? `${HISTORY_KEY}:${userId}` : "";
}

export function readComposerHistory(key: string): string[] {
  if (!key) return [];
  try {
    const stored: unknown = JSON.parse(window.localStorage.getItem(key) || "[]");
    return Array.isArray(stored) ? stored.filter((entry): entry is string => typeof entry === "string") : [];
  } catch {
    return [];
  }
}
