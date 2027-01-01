import { Suspense, lazy, useState } from "react";

import { text, useLocale } from "../../i18n/index";
import { citesKnowledge } from "./answerPassages";
import { EMPTY_DRAFT, type CorrectionDraft } from "./correctionModel";
import "./answer-corrections.css";

const AnswerCorrectionPanel = lazy(async () => ({
  default: (await import("./AnswerCorrectionPanel")).AnswerCorrectionPanel,
}));

type Props = { sessionId: string; messageId: string; content: string; disabled: boolean };

function CorrectionEntry(props: Props) {
  const locale = useLocale();
  const [open, setOpen] = useState(false);
  // Kept here, so closing the panel by accident does not lose what was typed.
  const [draft, setDraft] = useState<CorrectionDraft>(EMPTY_DRAFT);
  // Also kept here: a save outlives the panel, and a reopened one must not send the same draft again.
  const [saving, setSaving] = useState(false);
  return (
    <>
      <button type="button" className="message-feedback__button answer-correction__entry" aria-haspopup="dialog"
        aria-expanded={open} disabled={props.disabled} onClick={() => setOpen(true)}>
        {text(locale, "Suggest correction", "Korrektur vorschlagen")}
      </button>
      {open ? (
        <Suspense fallback={null}>
          <AnswerCorrectionPanel {...props} draft={draft} setDraft={setDraft} saving={saving} setSaving={setSaving}
            onClose={() => setOpen(false)} />
        </Suspense>
      ) : null}
    </>
  );
}

/** Next to the answer's feedback, only for a reply that cites workspace knowledge. */
export function AnswerCorrectionButton({ sessionId, ...props }: Omit<Props, "sessionId"> & { sessionId?: string | null }) {
  if (!sessionId || !citesKnowledge(props.content)) return null;
  return <CorrectionEntry key={`${sessionId}:${props.messageId}`} sessionId={sessionId} {...props} />;
}
