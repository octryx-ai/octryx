// The connectors installed on this server (GET installed-connectors, any signed-in user). Forms offer only these.
import { useCallback, useEffect, useState } from "react";

export type InstalledConnector = { key: string; label: string; knowledge: boolean; tools: number };
export type InstalledConnectors = { status: "loading" | "unavailable" | "ready"; native: InstalledConnector[] };
export type InstalledConnectorsState = InstalledConnectors & { retry: () => void };
export type ConnectorOption = [value: string, label: string];

const ADDRESS = "/admin/chat/api/panel/installed-connectors";
const LOADING: InstalledConnectors = { status: "loading", native: [] };
const UNAVAILABLE: InstalledConnectors = { status: "unavailable", native: [] };

/** The answer's native connectors, or null when it is not a connector list. */
export function readInstalledConnectors(payload: unknown): InstalledConnector[] | null {
  const native = (payload as { native?: unknown } | null)?.native;
  if (!Array.isArray(native)) return null;
  return native.flatMap((row) => (row && typeof row.key === "string" && row.key ? [{
    key: row.key, label: typeof row.label === "string" && row.label ? row.label : row.key,
    knowledge: row.knowledge === true, tools: typeof row.tools === "number" && row.tools > 0 ? row.tools : 0,
  }] : []));
}

// Every form asks for itself: neither an answer nor a running request is shared, so none outlives its session.
export async function loadInstalledConnectors(): Promise<InstalledConnectors> {
  try {
    const response = await fetch(ADDRESS, { credentials: "same-origin", cache: "no-store", headers: { Accept: "application/json" } });
    const native = response.ok ? readInstalledConnectors(await response.json()) : null;
    return native ? { status: "ready", native } : UNAVAILABLE;
  } catch {
    return UNAVAILABLE;
  }
}

export function useInstalledConnectors(wanted = true): InstalledConnectorsState {
  const [state, setState] = useState<InstalledConnectors>(LOADING);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!wanted) return undefined;
    let current = true;
    setState(LOADING);
    void loadInstalledConnectors().then((next) => { if (current) setState(next); });
    return () => { current = false; };
  }, [wanted, attempt]);
  const retry = useCallback(() => setAttempt((value) => value + 1), []);
  return { ...state, retry };
}

/** Whether a selection may be saved: nothing selected, or one that is offered now (never while loading or failed). */
export function isOffered(offered: ConnectorOption[], selected: string): boolean {
  return !selected || offered.some(([value]) => value === selected);
}

/** The offered options plus the selected value when it is not offered, so the form shows it instead of another one. */
export function withStoredOption(offered: ConnectorOption[], selected: string, status: InstalledConnectors["status"]): ConnectorOption[] {
  if (isOffered(offered, selected)) return offered;
  return [...offered, [selected, status === "ready" ? `${selected} (not installed)` : selected]];
}

/** Of the options a form supports, those whose connector is installed. */
export function installedOptions(supported: ConnectorOption[], native: InstalledConnector[]): ConnectorOption[] {
  return supported.filter(([value]) => native.some((entry) => entry.key === value));
}

/** The connectors a step may use: installed, with at least one tool. */
export function stepConnectorOptions(installed: InstalledConnectorsState): ConnectorOption[] {
  return installed.native.filter((entry) => entry.tools > 0).map((entry): ConnectorOption => [entry.key, entry.label]);
}
