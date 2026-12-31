import { providerKnowledge } from "../../../features/providers/installedKnowledge";
import { reasonText } from "../../../features/workspaceKnowledge/connectorReasons";
import type { ConnectorKind } from "../../../features/workspaceKnowledge/connectorTypes";
import { gitConnectionRefusalText } from "./gitConnectionModel";

export function scopeHint(kind: ConnectorKind): string {
  return providerKnowledge.find((item) => item.kind === kind)?.hint ?? "";
}

/** A refused save that belongs to the scope (page-tree shape 422, or a space outside the connection's allowlist,
 *  409 scope_not_allowed), shown next to the scope fields; null for any other failure. */
export function scopeRefusalText(error: unknown): string | null {
  const record = error && typeof error === "object" ? (error as { reason?: unknown; field?: unknown }) : null;
  const reason = typeof record?.reason === "string" ? record.reason : null;
  if (!reason) return null;
  for (const item of providerKnowledge) {
    const message = item.refusal?.(reason, record?.field, reasonText(reason));
    if (message) return message;
  }
  const connection = gitConnectionRefusalText(reason);
  if (connection) return connection;
  return null;
}
