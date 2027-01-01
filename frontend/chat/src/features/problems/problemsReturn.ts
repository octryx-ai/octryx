// The way back from a fix: what the Problems page showed when a fix link was followed, kept for this browser tab.

export type ProblemsReturn = {
  // The Workspace shown ("" = all) and whether "All workspaces" was chosen.
  workspaceId: string;
  all: boolean;
  kind: string;
  severity: string;
  key: string;
  title: string;
  // The `kind` of the address then; a later link with another one is a new question and is not overridden.
  addressKind: string;
  at: number;
};

const KEY = "octryx.problems.return";
const MAX_AGE_MS = 60 * 60 * 1000;

function storage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.sessionStorage ?? null;
  } catch {
    return null;
  }
}

export function saveProblemsReturn(value: Omit<ProblemsReturn, "at">): void {
  try {
    storage()?.setItem(KEY, JSON.stringify({ ...value, at: Date.now() }));
  } catch {
    // Without storage the fix link still works; only the way back starts unfiltered.
  }
}

export function readProblemsReturn(addressKind: string): ProblemsReturn | null {
  try {
    const value = JSON.parse(storage()?.getItem(KEY) ?? "null") as Partial<ProblemsReturn> | null;
    if (!value || typeof value.key !== "string" || typeof value.at !== "number") return null;
    if (Date.now() - value.at > MAX_AGE_MS || (value.addressKind ?? "") !== addressKind) return null;
    return {
      workspaceId: String(value.workspaceId ?? ""), all: value.all === true, kind: String(value.kind ?? ""),
      severity: String(value.severity ?? ""), key: value.key, title: String(value.title ?? ""), addressKind, at: value.at,
    };
  } catch {
    return null;
  }
}

export function clearProblemsReturn(): void {
  try {
    storage()?.removeItem(KEY);
  } catch {
    // Nothing was kept.
  }
}
