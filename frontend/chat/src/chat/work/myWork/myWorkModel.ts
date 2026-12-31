import { identityName, identityPack } from "../../../providers/workSources";
import { text, type Locale } from "../../../i18n/index";
import type { WorkItem } from "../workItemTypes";
import { assigneeFilterOptions } from "../workPeople";

// Never matched by e-mail or name: only the person's explicit choice counts.

export type SourceIdentity = { accountId: string; displayName: string };

export type MyWorkState =
  | { kind: "loading" }
  | { kind: "unavailable" }
  | { kind: "error"; message: string }
  | { kind: "unset" }
  | { kind: "set"; identity: SourceIdentity };

export type WorkItemsScope = "mine" | "all";

/** The one source whose assignees the server accepts as an identity. */
export const IDENTITY_SOURCE = identityPack?.key ?? "";

export const IDENTITY_LOAD_FAILED = "Your work identity could not be loaded.";
const UNKNOWN_PERSON = `This person has no ${identityName} items in this Workspace. Choose someone from the list.`;

export type MyWorkGap = { title: string; body: string };

export function identityOptions(items: WorkItem[]) {
  return assigneeFilterOptions(items.filter((item) => item.source_type === IDENTITY_SOURCE));
}

const optionalText = (locale: Locale) => text(locale, "Connecting an external system is optional.", "Ein externes System anzubinden ist optional.");

/** Assigned items, but no installed source in which the person could choose who they are. */
export function noIdentityGap(locale: Locale = "en"): MyWorkGap {
  return {
    title: text(locale, "No identity to choose", "Keine Identität zur Auswahl"),
    body: `${text(locale, "This Workspace has assigned work items, but none from a source that lets you choose who you are. "
      + "All items stay available.", "Dieser Workspace hat zugewiesene Vorgänge, aber keinen aus einer Quelle, in der Sie sich "
      + "auswählen können. Alle Vorgänge bleiben verfügbar.")} ${optionalText(locale)}`,
  };
}

/** Why My work has nobody to offer, or null when the choice (or the state's own message) applies. */
export function myWorkGap(items: WorkItem[], state: MyWorkState, locale: Locale = "en"): MyWorkGap | null {
  if (state.kind === "loading" || state.kind === "error") return null;
  const optional = optionalText(locale);
  if (!items.length) {
    return {
      title: text(locale, "No work items yet", "Noch keine Vorgänge"),
      body: `${text(locale, "Work items appear here once this Workspace has some.",
        "Vorgänge erscheinen hier, sobald dieser Workspace welche hat.")} ${optional}`,
    };
  }
  if (!assigneeFilterOptions(items).values.length) {
    return {
      title: text(locale, "No assigned work items yet", "Noch keine zugewiesenen Vorgänge"),
      body: `${text(locale, "Work items appear here once items in this Workspace are assigned to people.",
        "Vorgänge erscheinen hier, sobald sie in diesem Workspace Personen zugewiesen sind.")} ${optional}`,
    };
  }
  if (state.kind === "unavailable" || identityOptions(items).values.length) return null;
  return noIdentityGap(locale);
}

export function myWorkPath(workspaceId: string): string {
  return `/api/v1/workspaces/${encodeURIComponent(workspaceId)}/work/me`;
}

export function readSourceIdentity(payload: unknown): SourceIdentity | null {
  if (!payload || typeof payload !== "object") return null;
  const record = payload as Record<string, unknown>;
  const accountId = typeof record.account_id === "string" ? record.account_id.trim() : "";
  if (!accountId) return null;
  const displayName = typeof record.display_name === "string" ? record.display_name.trim() : "";
  return { accountId, displayName: displayName || accountId };
}

export function myWorkStateFrom(status: number, payload: unknown): MyWorkState {
  if (status === 404) return { kind: "unavailable" };
  if (status < 200 || status >= 300) {
    const detail = payload && typeof payload === "object" ? (payload as { detail?: unknown }).detail : null;
    const code = detail && typeof detail === "object" ? (detail as { code?: unknown }).code : null;
    if (identityPack && code === identityPack.identity?.unknownAccount) {
      return { kind: "error", message: UNKNOWN_PERSON };
    }
    const message = typeof detail === "string" ? detail
      : detail && typeof detail === "object" && typeof (detail as { message?: unknown }).message === "string"
        ? String((detail as { message: string }).message) : "";
    return { kind: "error", message: message || IDENTITY_LOAD_FAILED };
  }
  const identity = readSourceIdentity(payload);
  return identity ? { kind: "set", identity } : { kind: "unset" };
}

export function readStoredScope(value: string | null | undefined): WorkItemsScope | null {
  return value === "mine" || value === "all" ? value : null;
}

export function scopeStorageKey(workspaceId: string): string {
  return `octryx.work.scope.${workspaceId}`;
}

export function defaultScope(state: MyWorkState, stored: WorkItemsScope | null = null): WorkItemsScope {
  if (state.kind === "unavailable" || state.kind === "error") return "all";
  return stored ?? "mine";
}

/** Without an identity, and with nobody to choose, Work opens on all items until the person asks for My work. */
export function openingScope(scope: WorkItemsScope, chosen: boolean, state: MyWorkState, items: WorkItem[]): WorkItemsScope {
  return !chosen && state.kind === "unset" && !identityOptions(items).values.length ? "all" : scope;
}

export function itemsInScope(items: WorkItem[], scope: WorkItemsScope, state: MyWorkState): WorkItem[] {
  if (scope !== "mine") return items;
  if (state.kind !== "set") return [];
  return items.filter((item) => (item.assignee || "").trim() === state.identity.accountId);
}

export function needsChoice(scope: WorkItemsScope, state: MyWorkState, changing = false): boolean {
  return scope === "mine" && (state.kind !== "set" || changing);
}

/** The server's own error text is shown as sent; only this page's messages are translated. */
function errorText(message: string, locale: Locale): string {
  if (message === IDENTITY_LOAD_FAILED) return text(locale, message, "Ihre Identität konnte nicht geladen werden.");
  if (message === UNKNOWN_PERSON) {
    return text(locale, message, `Diese Person hat in diesem Workspace keine ${identityName}-Vorgänge. Wählen Sie jemanden aus der Liste.`);
  }
  return message;
}

export function myWorkMessage(state: MyWorkState, locale: Locale = "en"): string {
  if (state.kind === "loading") return text(locale, "Loading your work identity…", "Ihre Identität wird geladen…");
  if (state.kind === "unavailable") {
    return text(locale, "My work needs configuration: this server cannot store your work identity yet. All items stay available.",
      "Meine Arbeit muss konfiguriert werden: Dieser Server kann Ihre Identität noch nicht speichern. Alle Vorgänge bleiben verfügbar.");
  }
  if (state.kind === "error") return errorText(state.message, locale);
  if (state.kind === "unset") {
    return text(locale, `Choose who you are in ${identityName}. My work then shows the items assigned to you.`,
      `Wählen Sie, wer Sie in ${identityName} sind. Meine Arbeit zeigt dann die Ihnen zugewiesenen Vorgänge.`);
  }
  return "";
}
