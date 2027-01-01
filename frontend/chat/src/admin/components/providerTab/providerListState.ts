import { useEffect, useRef, useState } from "react";

import { takeAdminSection } from "../../config/adminPageSection";
import { connectionView } from "./providerConnection";

export type ProviderState = "" | "attention" | "on" | "off";

const needsAttention = (provider: Record<string, any>) => connectionView(provider).tone === "attention";

export function matchesState(provider: Record<string, any>, state: ProviderState): boolean {
  if (state === "attention") return needsAttention(provider);
  return !state || Boolean(provider.is_active) === (state === "on");
}

/** Disturbed connections first; the server's order otherwise. */
export function attentionFirst<T extends Record<string, any>>(providers: T[]): T[] {
  return [...providers.filter(needsAttention), ...providers.filter((provider) => !needsAttention(provider))];
}

/** The ids that appeared after the list was first shown (a provider just added). */
export function useNewProviders(ids: string[]): (id: string) => boolean {
  const known = useRef<Set<string> | null>(null);
  if (!known.current && ids.length) known.current = new Set(ids);
  return (id) => known.current !== null && !known.current.has(id);
}

/** Opens the connection another page asked for, once, as soon as it is in the list. */
export function useRequestedProvider(ids: string[], open: (id: string) => void): void {
  const [requested] = useState(() => takeAdminSection("providers"));
  const done = useRef(false);
  const found = requested !== null && ids.includes(requested);
  useEffect(() => {
    if (!found || !requested || done.current) return;
    done.current = true;
    open(requested);
  }, [found, requested, open]);
}
