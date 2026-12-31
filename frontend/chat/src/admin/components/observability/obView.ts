import { useCallback, useEffect, useState } from "react";

// Keeps a page's filters and last opened row for this browser tab, so coming back shows the list as it was left.
export type OpsView = Record<string, string | number>;
export type AddressFilters<T> = { names: string[]; read: (search: string) => Partial<T> | null };

const KEY = "octryx:ops-view:";

function readKey(key: string): string | null {
  try {
    return window.sessionStorage.getItem(KEY + key);
  } catch {
    return null;
  }
}

function writeKey(key: string, value: string | null) {
  try {
    if (value === null) window.sessionStorage.removeItem(KEY + key);
    else window.sessionStorage.setItem(KEY + key, value);
  } catch {
    // Storage is blocked: the page works, it only forgets its filters.
  }
}

function readSaved<T extends OpsView>(page: string, defaults: T): Partial<T> {
  try {
    const saved = JSON.parse(readKey(page) ?? "{}") as Record<string, unknown>;
    return Object.fromEntries(Object.entries(saved).filter(([name, value]) => typeof value === typeof defaults[name])) as Partial<T>;
  } catch {
    return {};
  }
}

/** Removes filters from the address once the page no longer shows them. */
export function clearAddress(names: string[]) {
  if (typeof window === "undefined" || !window.history?.replaceState || !window.location.href) return;
  const url = new URL(window.location.href);
  for (const name of names) url.searchParams.delete(name);
  if (url.toString() !== window.location.href) window.history.replaceState(window.history.state, "", url.toString());
}

/** Sets the filters another Operations page opens with. */
export function presetOpsView(page: string, view: OpsView) {
  clearAddress(["outcome", "policy", "decision"]);
  writeKey(page, JSON.stringify(view));
}

/** Filters of one page: the address wins over the saved view; changing a filter returns to the first page. */
export function useOpsView<T extends OpsView>(page: string, defaults: T, address?: AddressFilters<T>) {
  const [view, setView] = useState<T>(() => {
    const linked = address && typeof window !== "undefined" ? address.read(window.location.search) : null;
    return { ...defaults, ...(linked ?? readSaved(page, defaults)) };
  });
  useEffect(() => writeKey(page, JSON.stringify(view)), [page, view]);

  const change = useCallback((patch: Partial<T>) => {
    if (address) clearAddress(address.names);
    setView((current) => ({ ...current, ...("page" in current ? { page: 1 } : {}), ...patch }));
  }, [address]);
  const reset = () => change(defaults);
  const filtered = Object.keys(defaults).some((name) => name !== "page" && view[name] !== defaults[name]);
  return { view, change, reset, filtered };
}

/** Focuses the row's own control, or the row, once a closing drawer has handed its focus back. */
export function focusRow(key: string) {
  setTimeout(() => {
    if (typeof document === "undefined" || !document.querySelectorAll) return;
    const row = Array.from(document.querySelectorAll<HTMLElement>("[data-row-key]")).find((node) => node.dataset.rowKey === key);
    const target = row?.tabIndex === 0 ? row : row?.querySelector<HTMLElement>("button, a[href]");
    target?.focus();
  }, 0);
}

export const rememberRow = (page: string, key: string) => writeKey(`${page}:row`, key);

/** Back on a page: focuses the row that led away, once. */
export function useReturnToRow(page: string, ready: boolean) {
  useEffect(() => {
    if (!ready) return;
    const key = readKey(`${page}:row`);
    if (key === null) return;
    writeKey(`${page}:row`, null);
    focusRow(key);
  }, [page, ready]);
}
