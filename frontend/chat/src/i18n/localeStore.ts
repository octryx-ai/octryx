import { useSyncExternalStore } from "react";

export type Locale = "en" | "de";

export const DEFAULT_LOCALE: Locale = "en";
export const LOCALE_STORAGE_KEY = "octryx.locale";

const listeners = new Set<() => void>();
let current: Locale | null = null;

export function isLocale(value: unknown): value is Locale {
  return value === "en" || value === "de";
}

// Only a stored explicit choice counts; the browser's language is never consulted.
function readStoredLocale(): Locale {
  if (typeof window === "undefined") return DEFAULT_LOCALE;
  try {
    const stored = window.localStorage.getItem(LOCALE_STORAGE_KEY);
    return isLocale(stored) ? stored : DEFAULT_LOCALE;
  } catch {
    return DEFAULT_LOCALE;
  }
}

function storeLocale(locale: Locale): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(LOCALE_STORAGE_KEY, locale);
  } catch {
    // Blocked or full storage: the choice lasts until the page closes.
  }
}

function applyDocumentLanguage(locale: Locale): void {
  const root = typeof document === "undefined" ? null : document.documentElement;
  if (root) root.lang = locale;
}

function applyLocale(locale: Locale): void {
  const changed = getLocale() !== locale;
  current = locale;
  applyDocumentLanguage(locale);
  if (changed) listeners.forEach((listener) => listener());
}

export function getLocale(): Locale {
  current ??= readStoredLocale();
  return current;
}

export function setLocale(locale: Locale): void {
  if (!isLocale(locale)) return;
  applyLocale(locale);
  storeLocale(locale);
}

export function subscribeLocale(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function useLocale(): Locale {
  return useSyncExternalStore(subscribeLocale, getLocale, () => DEFAULT_LOCALE);
}

// A null key means another tab cleared the whole storage.
function onStorage(event: StorageEvent): void {
  if (event.key === LOCALE_STORAGE_KEY || event.key === null) applyLocale(readStoredLocale());
}

/** Called once by each entrypoint before its first render; a repeated call adds no second listener. */
export function initLocale(): void {
  applyDocumentLanguage(getLocale());
  if (typeof window !== "undefined") window.addEventListener("storage", onStorage);
}
