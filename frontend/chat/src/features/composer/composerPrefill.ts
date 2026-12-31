import { activeWorkspaceUser } from "../workspace/activeWorkspace";

const keyFor = (userId: string) => `octryx.composer.prefill.v2:${userId}`;
const TTL_MS = 2 * 60_000;

type Store = Pick<Storage, "getItem" | "setItem" | "removeItem">;

export function writeComposerPrefill(store: Store | null, projectId: string, text: string, now = Date.now()) {
  try {
    const owner = activeWorkspaceUser();
    if (!owner) return;
    store?.setItem(keyFor(owner), JSON.stringify({ projectId, text, at: now }));
  } catch {
    // Without storage the chat opens empty; the question is still on the page it came from.
  }
}

export function takeComposerPrefill(store: Store | null, projectId: string, now = Date.now(), owner = activeWorkspaceUser()): string {
  try {
    if (!owner) return "";
    const raw = store?.getItem(keyFor(owner));
    if (!raw) return "";
    const value = JSON.parse(raw) as { projectId?: unknown; text?: unknown; at?: unknown };
    const fresh = typeof value.at === "number" && now - value.at <= TTL_MS;
    const mine = value.projectId === projectId && typeof value.text === "string";
    if (!fresh || mine) store?.removeItem(keyFor(owner));
    return fresh && mine ? (value.text as string) : "";
  } catch {
    return "";
  }
}
