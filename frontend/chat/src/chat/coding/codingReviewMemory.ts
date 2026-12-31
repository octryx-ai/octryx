// What a reviewer wrote, chose and saved, per session. It is owned by the Coding page, not by the session detail or
// its review workspace: a closed step unmounts its body and a list refresh the whole detail, and neither unsaved text
// nor a save that finishes meanwhile may be lost with them.
import { useCallback, useState, useSyncExternalStore } from "react";

import type { WorkCodingReviewEvent } from "../work/workCodingReviewTypes";
import type { ReviewTarget } from "./changes/reviewTargets";
import type { ReviewFormState } from "./codingReviewWorkspaceModel";

export type ReviewMemory = {
  /** Events saved here; the loaded session detail does not have them until it is read again. */
  saved: WorkCodingReviewEvent[];
  drafts: Record<string, { target: ReviewTarget; form: ReviewFormState }>;
  chosen: ReviewTarget | null;
  saving: boolean;
  failure: { key: string; message: string | null } | null;
};

type Change = (current: ReviewMemory) => Partial<ReviewMemory>;

export type ReviewMemoryStore = {
  read: (sessionId: string) => ReviewMemory;
  update: (sessionId: string, change: Change) => void;
  subscribe: (listener: () => void) => () => void;
};

const NOTHING_YET: ReviewMemory = { saved: [], drafts: {}, chosen: null, saving: false, failure: null };

// A store, not React state: typing re-renders the review workspace, not the whole session page.
export function createReviewMemory(): ReviewMemoryStore {
  const sessions = new Map<string, ReviewMemory>();
  const listeners = new Set<() => void>();
  const read = (sessionId: string) => sessions.get(sessionId) ?? NOTHING_YET;
  return {
    read,
    update: (sessionId, change) => {
      const current = read(sessionId);
      sessions.set(sessionId, { ...current, ...change(current) });
      listeners.forEach((listener) => listener());
    },
    subscribe: (listener) => {
      listeners.add(listener);
      return () => { listeners.delete(listener); };
    },
  };
}

/** The session's memory in the given store; without one it lasts as long as the component that asks. */
export function useReviewMemory(sessionId: string, store?: ReviewMemoryStore): [ReviewMemory, (change: Change) => void] {
  const [own] = useState(createReviewMemory);
  const used = store ?? own;
  const read = () => used.read(sessionId);
  const memory = useSyncExternalStore(used.subscribe, read, read);
  const update = useCallback((change: Change) => used.update(sessionId, change), [used, sessionId]);
  return [memory, update];
}

/** The loaded events and the ones saved since, each once. */
export function withSavedEvents(loaded: WorkCodingReviewEvent[], saved: WorkCodingReviewEvent[]): WorkCodingReviewEvent[] {
  const added = saved.filter((event) => !loaded.some((known) => known.id === event.id));
  return added.length ? [...loaded, ...added] : loaded;
}
