// The turn's options of one chat (model, effort, permission mode), kept on this phone per chat; a new chat starts
// with the last model and effort, and always with "Ask first".

import { useRef, useState } from "react";
import {
  initialTurnOptions, readTurnOptions, turnOptionsKey, turnOptionsToStore, withoutSentPick, type TurnOptions,
} from "./mobileTurnOptions";

export function useTurnOptions(threadId: string | null) {
  const [options, setOptions] = useState<TurnOptions>(() => {
    try {
      return initialTurnOptions(threadId, (key) =>
        window.localStorage.getItem(key),
      );
    } catch {
      return initialTurnOptions(threadId, () => null);
    }
  });
  // A send ends after later renders: it must see the options of that moment, not those it was started with.
  const latest = useRef(options);
  const show = (next: TurnOptions) => {
    latest.current = next;
    setOptions(next);
  };
  const update = (patch: Partial<TurnOptions>) => {
    const next = { ...latest.current, ...patch };
    show(next);
    try {
      for (const [key, value] of turnOptionsToStore(threadId, next))
        window.localStorage.setItem(key, value);
    } catch {
      // private mode: the choice lasts for this screen
    }
  };
  // The chat may have been left and reopened during the send, so the stored options are spent on their own.
  const spendModelPick = (sent: TurnOptions) => {
    show(withoutSentPick(latest.current, sent));
    if (!threadId) return;
    try {
      const key = turnOptionsKey(threadId);
      const stored = window.localStorage.getItem(key);
      if (stored !== null)
        window.localStorage.setItem(key, JSON.stringify(withoutSentPick(readTurnOptions(stored), sent)));
    } catch {
      // private mode: nothing was stored
    }
  };
  return [options, update, spendModelPick] as const;
}
