// Lets a control outside the virtualized timeline bring one of its rows into view.
import { createContext, createElement, useCallback, useContext, useEffect, useRef, type MutableRefObject, type ReactNode } from "react";

type TimelineJump = (itemId: string) => boolean;

const TimelineJumpContext = createContext<MutableRefObject<TimelineJump | null> | null>(null);

export function TimelineJumpScope({ children }: { children?: ReactNode }) {
  const target = useRef<TimelineJump | null>(null);
  return createElement(TimelineJumpContext.Provider, { value: target }, children);
}

export function useTimelineJump(): TimelineJump {
  const target = useContext(TimelineJumpContext);
  return useCallback((itemId: string) => target?.current?.(itemId) ?? false, [target]);
}

export function useTimelineJumpTarget(jump: TimelineJump) {
  const target = useContext(TimelineJumpContext);
  useEffect(() => {
    if (!target) return undefined;
    target.current = jump;
    return () => {
      if (target.current === jump) target.current = null;
    };
  }, [target, jump]);
}

// The row may be rendered only after the scroll, so the focus is retried for half a second.
export function focusTimelineItem(root: HTMLElement | null, itemId: string, attempts = 10) {
  const rows = Array.from(root?.querySelectorAll<HTMLElement>("[data-timeline-id]") ?? []);
  const row = rows.find((candidate) => candidate.dataset.timelineId === itemId);
  if (row) {
    row.tabIndex = -1;
    row.focus({ preventScroll: true });
  } else if (attempts > 0) {
    window.setTimeout(() => focusTimelineItem(root, itemId, attempts - 1), 50);
  }
}
