import { useEffect, useState } from "react";

import { useActiveWorkspace } from "./useActiveWorkspace";

// The bootstrap carries no Workspace roles, so an admin read answers: 200 for the Workspace's admins, 403 otherwise.
// Asked again when the area reopens, and valid only for its user and Workspace. Presentation only: pages keep the server check.
function useServerAnswer(url: string, key: string, ask: boolean): boolean {
  const [answer, setAnswer] = useState({ key: "", ok: false });

  useEffect(() => {
    if (!ask) return undefined;
    let current = true;
    setAnswer({ key, ok: false });
    fetch(url, { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then((response) => response.ok, () => false)
      .then((ok) => { if (current) setAnswer({ key, ok }); });
    return () => { current = false; };
  }, [url, key, ask]);

  return ask && answer.key === key && answer.ok;
}

export function useWorkspaceAdmin(isPlatformAdmin: boolean, projects: { id: string }[], enabled = true, userId = ""): boolean {
  const [activeId] = useActiveWorkspace(projects);
  const answer = useServerAnswer(
    `/api/v1/admin/operations/emergency-stop/history?workspace_id=${encodeURIComponent(activeId)}`,
    `${userId}:${activeId}`, !isPlatformAdmin && enabled && Boolean(activeId));
  return isPlatformAdmin || answer;
}

export function useAnyWorkspaceAdmin(isPlatformAdmin: boolean, enabled = true, userId = ""): boolean {
  const answer = useServerAnswer("/api/v1/admin/compliance-audit/kinds", `user:${userId}`, !isPlatformAdmin && enabled);
  return isPlatformAdmin || answer;
}
