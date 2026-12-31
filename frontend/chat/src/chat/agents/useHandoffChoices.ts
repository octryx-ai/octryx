// What a handoff can be requested for: the Workspace's known work items and the users with a connected agent client.
import { useEffect, useState } from "react";

import { loadClaims } from "./agentBoardApi";
import { loadAgentPresence } from "./agentPresenceApi";
import { readPresence } from "./agentPresenceModel";
import { readClaims } from "../../features/agents/agentBoardModel";
import type { BoardUser, BoardWorkItem } from "../../features/agents/agentBoardTypes";

export function useHandoffChoices(projectId: string, workItems: BoardWorkItem[]) {
  const [items, setItems] = useState<BoardWorkItem[]>(workItems);
  const [users, setUsers] = useState<BoardUser[]>([]);

  useEffect(() => {
    let current = true;
    loadClaims(projectId).then((payload) => {
      if (!current) return;
      const claimed = (readClaims(payload) ?? []).map((claim) => claim.workItem).filter((item): item is BoardWorkItem => item !== null);
      setItems((known) => uniqueBy([...known, ...claimed], (item) => item.id));
    }).catch(() => undefined);
    loadAgentPresence(projectId).then((payload) => {
      if (!current) return;
      const clients = readPresence(payload) ?? [];
      setUsers(uniqueBy(clients.filter((client) => client.userId).map((client) => ({ id: client.userId, name: client.user })), (user) => user.id));
    }).catch(() => undefined);
    return () => { current = false; };
  }, [projectId]);

  return { items, users };
}

function uniqueBy<T>(entries: T[], key: (entry: T) => string): T[] {
  const seen = new Set<string>();
  return entries.filter((entry) => {
    const id = key(entry);
    if (seen.has(id)) return false;
    seen.add(id);
    return true;
  });
}
