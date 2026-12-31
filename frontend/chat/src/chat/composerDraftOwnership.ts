// Which chat or workspace the composer's unsent input belongs to.
import { useRef } from "react";

import { createSendGuard, type SendGuard } from "./chatSendGuard";

// An open chat keeps its own context whatever workspace is active; a new chat belongs to its workspace.
export function composerDraftScope(sessionId: string | null | undefined, projectId: string): string {
  return sessionId ? `session:${sessionId}` : `new:${projectId}`;
}

export function hasUnsentComposerInput(input: {
  composerValue: string;
  draftAttachments: unknown[];
  uploadingAttachments: boolean;
}): boolean {
  return input.draftAttachments.length > 0 || input.uploadingAttachments;
}

// Async work keeps the function of the render it started in: false once the composer shows another context.
export function useDraftOwnership(scope: string): () => boolean {
  const shown = useRef(scope);
  shown.current = scope;
  return () => shown.current === scope;
}

// A failed send keeps its idempotency key for a retry; in another context that key would name the wrong message.
export function useScopedSendGuard(scope: string): SendGuard {
  const guards = useRef(new Map<string, SendGuard>()).current;
  const existing = guards.get(scope);
  if (existing) return existing;
  const created = createSendGuard();
  guards.set(scope, created);
  return created;
}
