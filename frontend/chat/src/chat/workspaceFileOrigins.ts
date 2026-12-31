// Where a working file came from: attached to a user message (input) or produced by a tool call (result).
import type { ChatMessage } from "../chatThreadTypes";
import type { WorkspaceFileEntry } from "../chatWorkspaceTypes";
import { parseChatTimestamp } from "../features/format/chatTimestamp";

export type FileOrigin = { kind: "input" | "result" | "unknown";messageId: string; label: string; at: string | null };
export type FileOrigins = ReadonlyMap<string, FileOrigin>;
export type OriginFileEntry = WorkspaceFileEntry & { origin?: FileOrigin };

// The block the composer appends to a prompt sent with attachments (messageSendActions.ts).
const ATTACHMENT_MARKER = "\n\nAttached workspace files:\n";
const ATTACHMENT_LINE = /^- .+? \| path: (.+) \([^()]*, \d+ bytes\)$/;

function attachedPaths(content: string): string[] {
  const start = content.lastIndexOf(ATTACHMENT_MARKER);
  if (start < 0) return [];
  return content.slice(start + ATTACHMENT_MARKER.length).split("\n")
    .map((line) => ATTACHMENT_LINE.exec(line)?.[1] ?? "")
    .filter(Boolean);
}

/** Origins by absolute file path, from one session's messages. An attached file stays an input when a tool returns it;
 * while older messages are missing, a returned file may have been attached there, so its origin is unknown. */
export function collectFileOrigins(messages: readonly ChatMessage[], olderMessagesMissing = false): FileOrigins {
  const origins = new Map<string, FileOrigin>();
  for (const message of messages) {
    if (message.role === "user") {
      const label = message.authorName || "User message";
      for (const path of attachedPaths(message.content || "")) {
        origins.set(path, { kind: "input", messageId: message.id, label, at: message.createdAt });
      }
    }
    for (const event of message.toolEvents ?? []) {
      for (const artifact of event.artifacts ?? []) {
        if (!artifact?.path || origins.get(artifact.path)?.kind === "input") continue;
        origins.set(artifact.path, olderMessagesMissing
          ? { kind: "unknown", messageId: message.id, label: "Unknown (older messages not loaded)", at: null }
          : { kind: "result", messageId: message.id, label: "Assistant answer", at: message.createdAt || event.createdAt });
      }
    }
  }
  return origins;
}

export function withFileOrigins(files: WorkspaceFileEntry[], origins: FileOrigins | undefined): OriginFileEntry[] {
  if (!origins?.size) return files;
  return files.map((file) => {
    const origin = origins.get(file.path);
    return origin ? { ...file, origin } : file;
  });
}

export function attachmentTime(file: OriginFileEntry): string | null {
  return file.origin?.at || file.modifiedAt || file.createdAt || null;
}

function recentFirst(left: OriginFileEntry, right: OriginFileEntry): number {
  const time = (file: OriginFileEntry) => parseChatTimestamp(attachmentTime(file))?.getTime() ?? 0;
  return time(right) - time(left) || left.name.localeCompare(right.name);
}

export function splitAttachments(files: readonly OriginFileEntry[]) {
  const known = files.filter((file) => file.kind !== "directory" && (file.origin || file.toolName));
  return {
    inputs: known.filter((file) => file.origin?.kind === "input").sort(recentFirst),
    results: known.filter((file) => !file.origin || file.origin.kind === "result").sort(recentFirst),
    unknown: known.filter((file) => file.origin?.kind === "unknown").sort(recentFirst),
  };
}
