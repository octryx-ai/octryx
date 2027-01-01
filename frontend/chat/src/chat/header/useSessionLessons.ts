// "Propose lessons from this session": one model call reads what the session kept, and its drafts wait under
// Work › Coding rules › Lessons and checks for a second person. The answer shows in the menu entry itself.
import { useCallback, useEffect, useState } from "react";
import { readJson } from "../../features/format/adminPanelHelpers";
import { text, useLocale, type Locale } from "../../i18n/index";
import { refusalWords } from "../companion/companionPoolModel";
import type { PoolRequest, SessionPoolItem } from "./useSessionPool";

export const LESSONS_ACTION = "Propose lessons from this session";

export const lessonsPath = (workspaceId: string, sessionId: string) =>
  `/api/v1/workspaces/${encodeURIComponent(workspaceId)}/check-proposals/from-session/${encodeURIComponent(sessionId)}`;

export function lessonsWords(answer: unknown, locale: Locale = "en"): string {
  const found = answer as { proposal_ids?: unknown; already_known?: unknown } | null;
  const count = Array.isArray(found?.proposal_ids) ? found.proposal_ids.length : 0;
  const known = Array.isArray(found?.already_known) ? found.already_known.length : 0;
  if (count) return text(locale, `${count} ${count === 1 ? "lesson" : "lessons"} proposed: see Lessons and checks`,
    `${count} ${count === 1 ? "Erkenntnis" : "Erkenntnisse"} vorgeschlagen: siehe Erkenntnisse und Prüfungen`);
  if (known) return text(locale,
    `No new lesson: ${known === 1 ? "it is" : `all ${known} are`} known already, see Lessons and checks`,
    `Keine neue Erkenntnis: ${known === 1 ? "sie ist" : `alle ${known} sind`} schon bekannt, siehe Erkenntnisse und Prüfungen`);
  return text(locale, "No new lesson in this session", "Keine neue Erkenntnis in dieser Sitzung");
}

// No label of its own: the entry offers the action.
const IDLE: { label: string | null; disabled: boolean } = { label: null, disabled: false };

export function useSessionLessons(sessionId: string | null, workspaceId: string | null | undefined,
  request: PoolRequest = readJson): SessionPoolItem | null {
  const locale = useLocale();
  const [state, setState] = useState(IDLE);
  useEffect(() => setState(IDLE), [sessionId]);
  const onSelect = useCallback(() => {
    if (!sessionId || !workspaceId) return;
    setState({ label: text(locale, "Reading the session…", "Die Sitzung wird gelesen…"), disabled: true });
    request(lessonsPath(workspaceId, sessionId), { method: "POST", body: "{}" })
      .then((answer) => setState({ label: lessonsWords(answer, locale), disabled: true }))
      .catch((error) => setState({
        label: `${text(locale, "No lessons", "Keine Erkenntnisse")}: ${refusalWords(error, text(locale, "refused", "abgelehnt"))}`,
        disabled: false,
      }));
  }, [sessionId, workspaceId, request, locale]);
  const label = state.label ?? text(locale, LESSONS_ACTION, "Erkenntnisse aus dieser Sitzung vorschlagen");
  return sessionId && workspaceId ? { label, disabled: state.disabled, onSelect } : null;
}
