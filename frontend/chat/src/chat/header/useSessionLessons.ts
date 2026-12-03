// "Propose lessons from this session": one model call reads what the session kept, and its drafts wait under
// Work › Coding rules › Lessons and checks for a second person. The answer shows in the menu entry itself.
import { useCallback, useEffect, useState } from "react";
import { readJson } from "../../admin/utils/adminPanelHelpers";
import { refusalWords } from "../companion/companionPoolModel";
import type { PoolRequest, SessionPoolItem } from "./useSessionPool";

export const LESSONS_ACTION = "Propose lessons from this session";

export const lessonsPath = (workspaceId: string, sessionId: string) =>
  `/api/v1/workspaces/${encodeURIComponent(workspaceId)}/check-proposals/from-session/${encodeURIComponent(sessionId)}`;

export function lessonsWords(answer: unknown): string {
  const found = answer as { proposal_ids?: unknown; already_known?: unknown } | null;
  const count = Array.isArray(found?.proposal_ids) ? found.proposal_ids.length : 0;
  const known = Array.isArray(found?.already_known) ? found.already_known.length : 0;
  if (count) return `${count} ${count === 1 ? "lesson" : "lessons"} proposed: see Lessons and checks`;
  if (known) return `No new lesson: ${known === 1 ? "it is" : `all ${known} are`} known already, see Lessons and checks`;
  return "No new lesson in this session";
}

export function useSessionLessons(sessionId: string | null, workspaceId: string | null | undefined,
  request: PoolRequest = readJson): SessionPoolItem | null {
  const [state, setState] = useState({ label: LESSONS_ACTION, disabled: false });
  useEffect(() => setState({ label: LESSONS_ACTION, disabled: false }), [sessionId]);
  const onSelect = useCallback(() => {
    if (!sessionId || !workspaceId) return;
    setState({ label: "Reading the session…", disabled: true });
    request(lessonsPath(workspaceId, sessionId), { method: "POST", body: "{}" })
      .then((answer) => setState({ label: lessonsWords(answer), disabled: true }))
      .catch((error) => setState({ label: `No lessons: ${refusalWords(error, "refused")}`, disabled: false }));
  }, [sessionId, workspaceId, request]);
  return sessionId && workspaceId ? { ...state, onSelect } : null;
}
