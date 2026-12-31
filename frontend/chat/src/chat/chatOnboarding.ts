import { text, type Locale } from "../i18n/index";

export function unusedLaunchAgentNotice(
  agent: { name: string | null; reason: string },
): string {
  const name = agent.name || "The requested agent";
  const reasons: Record<string, string> = {
    inactive: `${name} is inactive, so it is not selected for this chat.`,
    unavailable:
      "The requested agent is not available to you, so it is not selected for this chat.",
    not_in_list: `${name} is not in this workspace's agent list, so it is not selected for this chat.`,
    not_selected: `${name} is not selected for this chat.`,
  };
  const reason =
    reasons[agent.reason] ??
    "The requested agent is not selected for this chat.";
  return `${reason} Sending uses this workspace's standard routing.`;
}

export const TEXT_ONLY_AGENT_HINT =
  "This agent works only with what you write in the chat: it cannot open documents, repositories or connected tools. Paste the text it should work with.";

export function agentAvailabilityNotice(
  agentAvailability: string,
  agentName: string,
): string {
  if (agentAvailability === "inactive") {
    return `${agentName || "This chat's agent"} is inactive. It must be activated again before it takes new requests.`;
  }
  if (agentAvailability === "unavailable") {
    return "The agent of this chat is no longer available to you. Start a new chat or choose another agent.";
  }
  return "";
}

const NO_WORKSPACE_LABELS = new Set([
  "",
  "global",
  "no project",
  "project required",
]);

function isNoWorkspaceLabel(name: string): boolean {
  return NO_WORKSPACE_LABELS.has(name.trim().toLowerCase());
}

export type WorkspaceHintSubject =
  | { kind: "global" }
  | { kind: "none" }
  // `name` is null while the selected workspace's name has not loaded.
  | { kind: "selected"; name: string | null };

// The selected id decides: a workspace may itself be named "Global".
export function workspaceHintSubject(
  projectName: string,
  projectId?: string | null,
): WorkspaceHintSubject {
  const name = (projectName || "").trim();
  const global = name.toLowerCase() === "global";
  const selected =
    projectId === undefined ? !isNoWorkspaceLabel(name) : Boolean(projectId);
  if (!selected) return { kind: global ? "global" : "none" };
  return { kind: "selected", name: isNoWorkspaceLabel(name) && !global ? null : name };
}

export function workspaceHint(
  projectName: string,
  projectId?: string | null,
): string {
  const subject = workspaceHintSubject(projectName, projectId);
  if (subject.kind === "selected") return "";
  const choose = "No workspace is selected. Choose one in the workspace switch to use its documents, repositories and connected tools.";
  return subject.kind === "global"
    ? `${choose} Without one, only capabilities allowed for Global chats are available.`
    : choose;
}

export function headerWorkspaceLabel(label: string, locale: Locale = "en"): string {
  const name = (label || "").trim();
  if (name.toLowerCase() === "global") return name;
  return isNoWorkspaceLabel(name) ? text(locale, "No workspace selected", "Kein Arbeitsbereich ausgewählt") : name;
}

// Carries the chat's workspace over instead of one remembered elsewhere.
export function knowledgeDocumentsHref(
  projectId: string | null | undefined,
): string {
  const params = new URLSearchParams({
    area: "knowledge",
    tab: "knowledgeSources",
  });
  if (projectId) params.set("workspace_id", projectId);
  return `/chat?${params.toString()}`;
}

export function shortRuntimeLabel(label: string): string {
  const value = (label || "").trim();
  const slash = value.indexOf(" / ");
  return slash > 0 ? value.slice(0, slash) : value;
}
