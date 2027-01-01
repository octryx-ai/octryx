// Closing a Work item returns to where it was opened: the same scroll position and the same card, row or plan. A plan
// that was decided meanwhile has left the review queue; the first plan still listed is next.
import { useEffect, useRef } from "react";

export type WorkPosition = { itemId: string; planId: string | null; scrollTop: number };

type PageRoot = Pick<Document, "activeElement" | "querySelector" | "querySelectorAll">;

const BODY = ".work-area__body";
const ENTRIES = "[data-plan-id], [data-work-item-id], [data-row-key]";

function returnTarget({ itemId, planId }: WorkPosition, entries: HTMLElement[]): HTMLElement | null {
  const by = (name: string, value: string) => entries.find((entry) => entry.getAttribute(name) === value);
  const item = by("data-work-item-id", itemId) ?? by("data-row-key", itemId) ?? null;
  if (!planId) return item;
  return by("data-plan-id", planId) ?? item ?? entries.find((entry) => entry.getAttribute("data-plan-id")) ?? null;
}

/** False when nothing on the page belongs to the closed item; the page is then left as it is. */
export function restoreWorkPosition(position: WorkPosition, root: PageRoot): boolean {
  const target = returnTarget(position, Array.from(root.querySelectorAll<HTMLElement>(ENTRIES)));
  if (!target) return false;
  const body = root.querySelector<HTMLElement>(BODY);
  if (body) body.scrollTop = position.scrollTop;
  // The side panel already gave the focus back to its opener when that is still there.
  if (body && root.activeElement && body.contains(root.activeElement)) return true;
  target.focus({ preventScroll: true });
  target.scrollIntoView?.({ block: "nearest", inline: "nearest" });
  return true;
}

export function useWorkReturn(workspaceId: string, itemId: string | null, planId: string | null): void {
  const opened = useRef<(WorkPosition & { workspaceId: string }) | null>(null);
  useEffect(() => {
    if (typeof document === "undefined" || typeof document.querySelectorAll !== "function") return;
    const last = opened.current;
    if (itemId) {
      const scrollTop = last?.itemId === itemId ? last.scrollTop : document.querySelector(BODY)?.scrollTop ?? 0;
      opened.current = { workspaceId, itemId, planId, scrollTop };
      return;
    }
    opened.current = null;
    if (last && last.workspaceId === workspaceId) restoreWorkPosition(last, document);
  }, [workspaceId, itemId, planId]);
}
