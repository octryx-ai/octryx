// The unsent message of each live or local Mac session, kept in memory while the app is open. A send belongs to the
// session, not to the page that started it: its result is there when the person comes back.

import { useSyncExternalStore, type SetStateAction } from "react";
import type { Picture } from "./liveSessionText";

type Fields = { draft: string; pictures: Picture[]; error: string; busy: boolean; forking: boolean };

function createDraft() {
  let fields: Fields = { draft: "", pictures: [], error: "", busy: false, forking: false };
  const listeners = new Set<() => void>();
  const setter = <K extends keyof Fields>(name: K) => (next: SetStateAction<Fields[K]>) => {
    const value = typeof next === "function" ? (next as (current: Fields[K]) => Fields[K])(fields[name]) : next;
    fields = { ...fields, [name]: value };
    listeners.forEach((listener) => listener());
  };
  return {
    read: () => fields,
    subscribe: (listener: () => void) => {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
    actions: {
      setDraft: setter("draft"),
      setPictures: setter("pictures"),
      setError: setter("error"),
      setBusy: setter("busy"),
      setForking: setter("forking"),
      // Claimed at once: a second tap before the next render still sees `busy` false.
      inFlight: { current: false },
    },
  };
}

const kept = new Map<string, ReturnType<typeof createDraft>>();

function keptDraft(key: string) {
  const existing = kept.get(key);
  if (existing) return existing;
  const created = createDraft();
  kept.set(key, created);
  return created;
}

export const liveDraftKey = (deviceId: string, peer: string) => JSON.stringify(["live", deviceId, peer]);
export const localDraftKey = (id: string) => JSON.stringify(["local", id]);

/** A send still under way keeps writing to its forgotten draft, which no page shows any more. */
export function clearMacSessionDrafts() {
  kept.clear();
}

export function useMacSessionDraft(key: string) {
  const { read, subscribe, actions } = keptDraft(key);
  return { ...useSyncExternalStore(subscribe, read), ...actions };
}
