// Sending, the pending prompt and the error line, kept per chat (or per workspace for a new chat).
import { useMemo, useRef, useState, type Dispatch, type SetStateAction } from "react";

import type { GenerateTaskResult } from "./chatGenerateCommands";

type SendState = { generateTaskResult: GenerateTaskResult; sending: boolean; pendingPrompt: string | null; error: string | null };
type SendStates = Record<string, SendState>;

const IDLE: SendState = { generateTaskResult: null, sending: false, pendingPrompt: null, error: null };

function fieldSetter<K extends keyof SendState>(
  setStates: Dispatch<SetStateAction<SendStates>>,
  scopeOf: () => string,
  field: K,
): Dispatch<SetStateAction<SendState[K]>> {
  return (action) => {
    const scope = scopeOf();
    setStates((states) => {
      const before = states[scope] ?? IDLE;
      const value = typeof action === "function"
        ? (action as (current: SendState[K]) => SendState[K])(before[field])
        : action;
      return before[field] === value ? states : { ...states, [scope]: { ...before, [field]: value } };
    });
  };
}

function settersFor(setStates: Dispatch<SetStateAction<SendStates>>, scopeOf: () => string) {
  return {
    setGenerateTaskResult: fieldSetter(setStates, scopeOf, "generateTaskResult"),
    setSending: fieldSetter(setStates, scopeOf, "sending"),
    setPendingPrompt: fieldSetter(setStates, scopeOf, "pendingPrompt"),
    setError: fieldSetter(setStates, scopeOf, "error"),
  };
}

// `sendSetters` keep writing to the chat of the render they came from; the others write to the chat on screen.
export function useScopedSendState(scope: string) {
  const [states, setStates] = useState<SendStates>({});
  const shown = useRef(scope);
  shown.current = scope;
  const shownSetters = useMemo(() => settersFor(setStates, () => shown.current), []);
  const sendSetters = useMemo(() => settersFor(setStates, () => scope), [scope]);
  const { sending, pendingPrompt, error, generateTaskResult } = states[scope] ?? IDLE;
  return {
    sending, pendingPrompt, error, sendSetters, generateTaskResult, setGenerateTaskResult: sendSetters.setGenerateTaskResult,
    setPendingPrompt: shownSetters.setPendingPrompt, setError: shownSetters.setError,
  };
}
