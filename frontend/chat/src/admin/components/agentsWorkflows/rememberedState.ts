// State a list keeps while one of its items is open: admin pages unmount when the tab changes. It lives in memory
// only, so a reload starts fresh.
import { useCallback, useEffect, useState, type Dispatch, type SetStateAction } from "react";

const memory = new Map<string, unknown>();
const places = new Map<string, { top: number; testId: string }>();
const SCROLLER = ".admin-panel__body";

export function useRemembered<T>(key: string, initial: T): [T, Dispatch<SetStateAction<T>>] {
  const [value, setValue] = useState<T>(() => (memory.has(key) ? (memory.get(key) as T) : initial));
  useEffect(() => { memory.set(key, value); }, [key, value]);
  return [value, setValue];
}

/** Returns `keep(testId)`, called before a row opens; once the list is `ready` again its scroll and row focus return. */
export function useReturnPlace(key: string, ready: boolean): (testId: string) => void {
  useEffect(() => {
    const place = ready ? places.get(key) : undefined;
    if (!place) return;
    places.delete(key);
    const scroller = document.querySelector<HTMLElement>(SCROLLER);
    if (scroller) scroller.scrollTop = place.top;
    document.querySelector<HTMLElement>(`[data-testid=${JSON.stringify(place.testId)}]`)?.focus({ preventScroll: true });
  }, [key, ready]);
  return useCallback((testId: string) => {
    places.set(key, { top: document.querySelector<HTMLElement>(SCROLLER)?.scrollTop ?? 0, testId });
  }, [key]);
}
