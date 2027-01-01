// The phone's page stack above the tabs (a chat, a Work item, a run): opening one pushes a browser history entry, so
// the system back gesture (Android, a browser) goes back a page; the app's own ‹ does the same through the history.

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { restoreScroll } from "./restoreScroll";

type Entry = { mDepth?: number } | null;

export function useDetailStack<T>() {
  const [stack, setStack] = useState<T[]>([]);
  const depth = useRef(0);
  depth.current = stack.length;
  // Where each page was scrolled when the next one opened above it (0: the tab's page).
  const offsets = useRef<number[]>([]);
  const shown = useRef(0);

  useLayoutEffect(() => {
    if (shown.current === stack.length) return;
    const returned = stack.length < shown.current;
    shown.current = stack.length;
    return restoreScroll(returned ? offsets.current[stack.length] ?? 0 : 0);
  }, [stack.length]);

  useEffect(() => {
    const onPop = (event: PopStateEvent) => {
      const wanted = Math.max(0, Number((event.state as Entry)?.mDepth ?? 0));
      // Every back goes at least one page back (entries of a stack a tab reset may still be in the history).
      setStack((current) => (current.length ? current.slice(0, Math.min(wanted, current.length - 1)) : current));
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const open = useCallback((page: T) => {
    offsets.current[depth.current] = window.scrollY ?? 0;
    setStack((current) => [...current, page]);
    window.history.pushState({ mDepth: depth.current + 1 }, "");
  }, []);

  // The page on top becomes another one (a new chat that started, a chat that opened from a run's step).
  const replace = useCallback((page: T) => {
    setStack((current) => (current.length ? [...current.slice(0, -1), page] : [page]));
    if (!depth.current) window.history.pushState({ mDepth: 1 }, "");
  }, []);

  const back = useCallback(() => {
    if (depth.current > 0 && (window.history.state as Entry)?.mDepth) window.history.back();
    else setStack((current) => current.slice(0, -1));
  }, []);

  // A tab or a notification starts over from the tab's page.
  const reset = useCallback(() => {
    offsets.current = [];
    setStack([]);
  }, []);

  return { page: stack.length ? stack[stack.length - 1] : null, open, replace, back, reset };
}
