import { useEffect } from "react";

const drafts = new Set<symbol>();
const settings = new Set<symbol>();

export function useWorkspaceDraft(dirty: boolean, kind: "chat" | "settings" = "chat") {
  useEffect(() => {
    if (!dirty) return;
    const key = Symbol();
    const group = kind === "settings" ? settings : drafts;
    group.add(key);
    const guard = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = true;
    };
    window.addEventListener?.("beforeunload", guard);
    return () => {
      group.delete(key);
      window.removeEventListener?.("beforeunload", guard);
    };
  }, [dirty, kind]);
}

export function confirmWorkspaceChange() {
  if (!drafts.size && !settings.size) return true;
  const changes = settings.size ? "Unsaved settings may be lost. " : "";
  const chat = drafts.size ? "Unsent attachments may be lost. " : "";
  return window.confirm(changes + chat + "Switch workspace?");
}

export function confirmThreadChange() {
  return !drafts.size || window.confirm("Unsent attachments may be lost. Change conversation?");
}

export function confirmSettingsChange() {
  return !settings.size || window.confirm("Discard unsaved workspace settings?");
}
