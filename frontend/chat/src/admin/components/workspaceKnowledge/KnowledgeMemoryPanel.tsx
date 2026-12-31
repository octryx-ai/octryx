import { useRef, useState } from "react";
import type { ComponentProps } from "react";
import { text, useLocale } from "../../../i18n/index";
import { KnowledgeNotice } from "./KnowledgeNotice";
import type { Notice } from "./KnowledgeNotice";
import { memoryApi } from "./memoryApi";
import type { MemoryItem } from "./memoryApi";
import { MemoryCorrectionPanel } from "./MemoryCorrectionPanel";
import type { Correction } from "./MemoryCorrectionPanel";
import { KnowledgeMemoryFeedback } from "./KnowledgeMemoryFeedback";
import { KnowledgeMemoryEmpty, KnowledgeMemoryFilters } from "./KnowledgeMemoryFilters";
import { MemorySwitches, MemoryTable } from "./KnowledgeMemoryParts";
import { PAST_STATES, visibleMemories } from "./memoryHistoryModel";
import { correctionPlaces, memoryRows, placeOf } from "./memoryRows";
import { MEMORY_NOTICES } from "./memoryText";
import { useMemoryOverview } from "./useMemoryOverview";
import "./memory.css";

// Before the first list arrived: loading, or why it failed with a retry.
function KnowledgeMemoryUnavailable({ notice, busy, onRetry }: { notice: Notice | null; busy: boolean; onRetry: () => void }) {
  const locale = useLocale();
  if (!notice) return <div className="admin-panel__hint" role="status">{text(locale, "Loading…", "Wird geladen…")}</div>;
  return (
    <div className="admin-panel__stack knowledge-memory">
      <KnowledgeNotice notice={notice} />
      <div className="phase20-sources__actions">
        <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={onRetry}>
          {text(locale, "Retry", "Erneut versuchen")}
        </button>
      </div>
    </div>
  );
}

function KnowledgeMemoryHead(filters: ComponentProps<typeof KnowledgeMemoryFilters>) {
  const locale = useLocale();
  return (
    <div className="knowledge-memory__head">
      <div className="admin-panel__hint">
        {text(locale, "Memories are not source evidence: answers show them as “from session of …”, never as a cited source.",
          "Erinnerungen sind keine Quellenbelege: Antworten zeigen sie als „Aus Sitzung vom …“, nie als zitierte Quelle.")}
      </div>
      <KnowledgeMemoryFilters {...filters} />
    </div>
  );
}

// What sessions remember for this Workspace: your personal memories and the team's. Memory is experience, not
// source evidence; the agent never cites it as a source. You can confirm, correct or forget your own memories;
// Workspace memories need the admin or owner role.
export function KnowledgeMemoryPanel({ workspaceId }: { workspaceId: string }) {
  const locale = useLocale();
  const { overview, view, show, busy, notice, clearNotice, run } = useMemoryOverview(workspaceId);
  const [correction, setCorrection] = useState<Correction | null>(null);
  const corrected = useRef(new Map<string, number>());

  if (!overview) return <KnowledgeMemoryUnavailable notice={notice} busy={busy} onRetry={() => void run(null)} />;

  const places = correctionPlaces(overview.items, corrected.current);
  const items = memoryRows(visibleMemories(overview.items, view.state), view.history, places);
  // A version outside the current filter, or not loaded without the history, is brought into the list.
  const select = (id: string) => {
    const loaded = overview.items.find((item) => item.id === id);
    show({ item: id, history: view.history || !loaded || PAST_STATES.includes(loaded.state),
      state: loaded && loaded.state === view.state ? view.state : "" });
  };

  const correct = (item: MemoryItem) => {
    clearNotice();
    setCorrection({ item, text: item.text ?? "" });
  };
  const saveCorrection = () => {
    if (!correction?.text.trim()) return;
    const { item, text: wording } = correction;
    void run(async () => {
      await memoryApi.correct(workspaceId, item.id, wording.trim());
      corrected.current.set(item.id, placeOf(item, places));
      setCorrection(null);
    }, MEMORY_NOTICES.corrected);
  };
  const forget = (item: MemoryItem) => {
    const question = text(locale, "Forget this memory? Its text, and the text of its earlier versions, is erased for good.",
      "Diese Erinnerung vergessen? Ihr Text und der Text ihrer früheren Versionen werden endgültig gelöscht.");
    if (!window.confirm(question)) return;
    void run(() => memoryApi.forget(workspaceId, item.id), MEMORY_NOTICES.forgotten);
  };

  return (
    <div className="admin-panel__stack knowledge-memory">
      <KnowledgeMemoryHead view={view} show={show} withState={overview.items.length > 0 || Boolean(view.state)} />

      <MemorySwitches overview={overview} workspaceId={workspaceId} busy={busy} run={run} />

      {notice && !correction ? <KnowledgeNotice notice={notice} /> : null}
      {correction ? (
        <MemoryCorrectionPanel correction={correction} busy={busy} notice={notice} onSave={saveCorrection}
          onChange={(wording) => setCorrection({ ...correction, text: wording })}
          onClose={() => { clearNotice(); setCorrection(null); }} />
      ) : null}

      {items.length ? (
        <MemoryTable items={items} known={overview.items} selectedId={view.item} onSelect={select} workspaceId={workspaceId}
          busy={busy} run={run} correct={correct} forget={forget} />
      ) : <KnowledgeMemoryEmpty view={view} show={show} historyLoaded={view.history && !busy && !notice?.error} />}

      {overview.may_author ? <KnowledgeMemoryFeedback workspaceId={workspaceId} /> : null}
    </div>
  );
}
