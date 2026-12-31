import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { text, useLocale } from "../../i18n/index";
import { SidePanel } from "../../layout/SidePanel";
import { answerPassages, readablePassage } from "./answerPassages";
import { CorrectionDetail } from "./CorrectionDetail";
import { CorrectionForm } from "./CorrectionForm";
import { correctionStateText, EMPTY_DRAFT, failureText, type CorrectionDraft } from "./correctionModel";
import { correctionsApi } from "./correctionsApi";
import type { Correction, CorrectionList } from "./correctionsApi";
import { useAnswerCorrections } from "./useAnswerCorrections";

export type AnswerCorrectionPanelProps = {
  sessionId: string;
  messageId: string;
  content: string;
  disabled: boolean;
  draft: CorrectionDraft;
  setDraft: (draft: CorrectionDraft) => void;
  saving: boolean;
  setSaving: (saving: boolean) => void;
  onClose: () => void;
};

function SavedCorrections({ items, disabled, onOpen }: {
  items: Correction[]; disabled: boolean; onOpen: (id: string) => void;
}) {
  const locale = useLocale();
  if (!items.length) return null;
  return (
    <section className="answer-correction__saved">
      <h3 className="answer-correction__heading">{text(locale, "Saved corrections", "Gespeicherte Korrekturen")}</h3>
      <ul>
        {items.map((item) => (
          <li key={item.id}>
            <button type="button" className="answer-correction__row" disabled={disabled} onClick={() => onOpen(item.id)}>
              <span>{readablePassage(item.quote)}</span>
              <small>{correctionStateText(locale, item.state)}</small>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function CorrectionSteps({ props, api, state, data }: {
  props: AnswerCorrectionPanelProps; api: ReturnType<typeof correctionsApi>;
  state: ReturnType<typeof useAnswerCorrections>; data: CorrectionList;
}) {
  const { content, draft, setDraft, saving, setSaving } = props;
  const [openId, setOpenId] = useState<string | null>(null);
  const passages = useMemo(() => answerPassages(content), [content]);
  const disabled = props.disabled || state.busy || saving;
  const open = (id: string | null) => { state.clearError(); setOpenId(id); };
  const save = async ({ quote, evidenceKey, correction, category }: CorrectionDraft) => {
    // The draft is settled inside the request, so it is emptied also when the panel was closed meanwhile.
    const saved = await state.send(async () => {
      setSaving(true);
      try {
        const created = await api.create({ quote, correction, evidence_key: evidenceKey, answer_hash: data.answer_hash,
          ...(category === "other" ? {} : { category }) });
        setDraft(EMPTY_DRAFT);
        return created;
      } finally {
        setSaving(false);
      }
    });
    if (!saved) return;
    state.keep(saved);
    setOpenId(saved.id);
  };
  const confirm = async (id: string) => {
    const confirmed = await state.send(() => api.confirm(id));
    if (confirmed) state.keep(confirmed);
  };

  const item = data.items.find(({ id }) => id === openId);
  if (item) {
    return (
      <CorrectionDetail key={`${item.id}:${item.state}`} api={api} item={item} answerHash={data.answer_hash}
        disabled={disabled} onBack={() => open(null)} onConfirm={() => void confirm(item.id)}
        onCheck={(answer) => state.send(() => api.check(item.id, answer))} />
    );
  }
  return (
    <>
      <CorrectionForm api={api} passages={passages} evidenceKeys={data.evidence_keys} draft={draft} setDraft={setDraft}
        disabled={disabled} onSave={(value) => void save(value)} />
      <SavedCorrections items={data.items} disabled={state.busy} onOpen={open} />
    </>
  );
}

// A panel reopened during a save has a list from before it, so the list is read again once the save has ended.
function useReloadAfterEarlierSave(saving: boolean, reload: () => Promise<void>) {
  const waiting = useRef(saving);
  useEffect(() => {
    if (saving || !waiting.current) return;
    waiting.current = false;
    void reload();
  }, [saving, reload]);
}

export function AnswerCorrectionPanel(props: AnswerCorrectionPanelProps) {
  const locale = useLocale();
  const { sessionId, messageId, content, saving, onClose } = props;
  const api = useMemo(() => correctionsApi(sessionId, messageId), [sessionId, messageId]);
  const state = useAnswerCorrections(api, content);
  const { blocked, data, error, busy, reload } = state;
  useReloadAfterEarlierSave(saving, reload);
  // Blocked content is not shown: evidence read before a revocation must not stay on screen.
  return createPortal(
    <SidePanel title={text(locale, "Correct this answer", "Diese Antwort korrigieren")} onClose={onClose}
      testId="answer-correction-panel">
      <div className="answer-correction">
        {blocked ? (
          <div className="answer-correction__error" role="alert">
            <span>{failureText(locale, blocked)}</span>
            <button type="button" className="ds-btn" disabled={busy} onClick={() => void reload()}>
              {text(locale, "Reload", "Neu laden")}
            </button>
          </div>
        ) : data ? (
          <CorrectionSteps props={props} api={api} state={state} data={data} />
        ) : (
          <p className="answer-correction__note" role="status">
            {text(locale, "Loading corrections…", "Korrekturen werden geladen…")}
          </p>
        )}
        {saving ? (
          <p className="answer-correction__note" role="status">{text(locale, "Saving correction…", "Korrektur wird gespeichert…")}</p>
        ) : null}
        {error && !blocked ? <p className="answer-correction__error" role="alert">{failureText(locale, error)}</p> : null}
      </div>
    </SidePanel>,
    document.body,
  );
}
