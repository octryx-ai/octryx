import type { ToolEvent } from "../chatThreadTypes";
import { providerChat } from "./providers/installedChat";

export const providerInlineTools = new Map(providerChat.flatMap((pack) => Object.entries(pack.inlineTools)));

const coreInlineTools = new Set([
  "save_python_script",
  "run_saved_python_script",
  "create_diagram",
  "edit_diagram",
]);

export function isInlineToolEvent(event: ToolEvent) {
  return coreInlineTools.has(event.toolName) || providerInlineTools.has(event.toolName);
}

export function hasInlineToolExecutionEvents(events: ToolEvent[]) {
  return events.some(isInlineToolEvent);
}
