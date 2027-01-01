import { useCallback, useEffect, useRef, useState } from "react";
import { useLocale } from "../../../i18n/index";
import type { Notice } from "./KnowledgeNotice";
import { memoryApi } from "./memoryApi";
import type { MemoryOverview } from "./memoryApi";
import { readMemoryView, withMemoryView } from "./memoryHistoryModel";
import type { MemoryView } from "./memoryHistoryModel";
import { failurePhrase, phraseText } from "./memoryText";
import type { Phrase } from "./memoryText";

const reasonOf = (err: unknown) => (err instanceof Error ? err.message : String(err));

// The Workspace's memory overview, with or without history; `run` performs an action and reloads it.
export function useMemoryOverview(workspaceId: string) {
  const locale = useLocale();
  const [overview, setOverview] = useState<MemoryOverview | null>(null);
  const [view, setView] = useState(() => readMemoryView(typeof window === "undefined" ? "" : window.location.search));
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<{ phrase: Phrase; error: boolean } | null>(null);
  const { history } = view;
  const wantedHistory = useRef(history);
  wantedHistory.current = history;
  const latestList = useRef(0);
  const running = useRef(0);

  // Filter and chosen entry live in the address, so Back from an origin session restores them.
  const show = (next: MemoryView) => {
    setView(next);
    if (typeof window === "undefined") return;
    window.history.replaceState(window.history.state, "", withMemoryView(window.location.href, next));
  };

  // Only the newest list request may fill the page.
  const refresh = useCallback(async () => {
    const request = ++latestList.current;
    const next = await memoryApi.list(workspaceId, wantedHistory.current);
    if (request === latestList.current) setOverview(next);
  }, [workspaceId]);

  const run = useCallback(async (action: (() => Promise<unknown>) | null, note?: Phrase) => {
    running.current += 1;
    setBusy(true);
    let saved = false;
    try {
      if (action) await action();
      saved = action !== null;
      await refresh();
      setOutcome(note ? { phrase: note, error: false } : null);
    } catch (err) {
      setOutcome({ phrase: failurePhrase(reasonOf(err), saved), error: true });
    } finally {
      running.current -= 1;
      setBusy(running.current > 0);
    }
  }, [refresh]);

  useEffect(() => {
    void run(null);
  }, [run, history]);

  const notice: Notice | null = outcome && { text: phraseText(locale, outcome.phrase), error: outcome.error };
  const clearNotice = () => setOutcome(null);
  return { overview, view, show, busy, notice, clearNotice, run };
}

export type RunMemoryAction = ReturnType<typeof useMemoryOverview>["run"];
