import { currentText } from "../observability/opsText";
import type { RestCall } from "./restApisApi";

export const callTimeText = (iso: string | null) => (iso ? new Date(iso).toLocaleString(currentText("", "de-DE") || undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "");

// The names come with the call (backend); null means none, or one removed since.
export const callUser = (call: RestCall) => call.user_name
  ?? (call.user_id ? currentText("Removed user", "Entfernter Benutzer") : currentText("Unknown", "Unbekannt"));
export const callWorkspace = (call: RestCall) => call.workspace_name
  ?? (call.workspace_id ? currentText("Removed Workspace", "Entfernter Workspace") : currentText("No Workspace", "Kein Workspace"));
