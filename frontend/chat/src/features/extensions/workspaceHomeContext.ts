import { createContext } from "react";
import type { ThreadSummary } from "../../chatThreadTypes";
import type { SlotRegistry } from "../../foundry/registry";

export type HomePayload = { conversations: readonly ThreadSummary[] };
export const WorkspaceHomeContext = createContext<SlotRegistry<HomePayload> | null>(null);
export const OpenWorkspaceHome = createContext<((id: string) => void) | null>(null);

export function workspaceHref(workspaceId: string, params: Record<string, string>) {
  return "/chat?" + new URLSearchParams({ ...params, workspace_id: workspaceId });
}
