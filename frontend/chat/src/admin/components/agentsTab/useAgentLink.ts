// Keeps `?agent_id=` and the open agent together: a link opens its agent once the list is loaded, and the list's own
// address names no agent. On every visit the address decides, not the agent that was open before.
import { useEffect, useRef } from "react";

import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import { readAgentIdFromSearch, writeAgentIdToUrl } from "../../../features/navigation/agentLinks";
import { selectedListAgent } from "./agentListModel";

export function useAgentLink(agents: unknown, selectedId: unknown, select: (id: string | null) => void) {
  const { visit } = useAdminNavigation();
  const requested = useRef("");
  // null: the address was not read yet.
  const readVisit = useRef<number | undefined | null>(null);
  const open = selectedListAgent(agents, selectedId)?.id ?? null;
  useEffect(() => {
    if (readVisit.current !== visit) {
      readVisit.current = visit;
      requested.current = readAgentIdFromSearch(window.location.search);
      if (selectedId && selectedId !== requested.current) {
        select(null);
        // Runs again without an open agent and then opens the requested one.
        if (open) return;
      }
    }
    const wanted = requested.current;
    if (wanted && !open) {
      if (!selectedListAgent(agents, wanted)) return;
      requested.current = "";
      select(wanted);
      return;
    }
    requested.current = "";
    writeAgentIdToUrl(open);
  }, [agents, open, select, selectedId, visit]);
}
