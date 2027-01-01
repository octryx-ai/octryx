// React state is read from the render closure, so a second Enter before the re-render would pass; the ref is claimed synchronously.
// A failed send keeps its idempotency key for an unchanged retry, so that never starts a second turn; a changed payload gets a new key.

export type SendGuard = {
  inFlight: boolean;
  draftKey: string | null;
  /** The payload `draftKey` was made for. */
  draftPayload?: string;
};

export function createSendGuard(): SendGuard {
  return { inFlight: false, draftKey: null };
}

export function claimSend(guard: SendGuard): boolean {
  if (guard.inFlight) {
    return false;
  }
  guard.inFlight = true;
  return true;
}

export function releaseSend(guard: SendGuard, { delivered }: { delivered: boolean }) {
  guard.inFlight = false;
  if (delivered) {
    guard.draftKey = null;
    guard.draftPayload = undefined;
  }
}

function randomKey() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `send-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
}

export function draftSendKey(guard: SendGuard, payload: string, makeKey: () => string = randomKey): string {
  if (!guard.draftKey || guard.draftPayload !== payload) {
    guard.draftKey = makeKey();
    guard.draftPayload = payload;
  }
  return guard.draftKey;
}
