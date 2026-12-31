import { useRef, useState, type Dispatch, type MutableRefObject, type SetStateAction } from "react";

import { text, useLocale } from "../../i18n/index";
import type { WorkChangePlan } from "./workChangePlanTypes";
import {
  checkClarificationDraft,
  isAnswerable,
  retainedClarification,
  type ClarificationAnswer,
} from "./workPlanClarificationModel";
import { answerProblemText, answersTotalProblemText, clarificationProblemText } from "./workPlanClarificationText";
import { planTime } from "./workPlansText";
import { useCanManageWork } from "./workAccess";

function without<T>(record: Record<string, T>, key: string): Record<string, T> {
  const next = { ...record };
  delete next[key];
  return next;
}

export type ClarificationAnswerResult = { ok: true } | { ok: false; message: string };
type Retained = NonNullable<ReturnType<typeof retainedClarification>>;
type DraftCheck = ReturnType<typeof checkClarificationDraft>;

// The answers a revised version was generated from, with who answered and what stayed open.
function RetainedAnswers({ retained }: { retained: Retained }) {
  const locale = useLocale();
  const open = retained.unanswered.length;
  return (
    <div className="work-change-plan__delta" data-testid="clarification-retained">
      <strong>{text(locale, "Answers from", "Antworten aus")} v{retained.sourceVersion}</strong>
      <span>
        {text(locale, "Answered by", "Beantwortet von")}{" "}
        {retained.answeredByLabel || text(locale, "a recorded user", "einer erfassten Person")}
        {retained.answeredAt ? ` · ${planTime(locale, retained.answeredAt)}` : ""}.{" "}
        {open
          ? text(locale, `${open} question${open === 1 ? " was" : "s were"} left unanswered.`,
            open === 1 ? "1 Frage blieb unbeantwortet." : `${open} Fragen blieben unbeantwortet.`)
          : text(locale, "Every question was answered.", "Alle Fragen wurden beantwortet.")}
      </span>
      {!retained.answeredByLabel && retained.answeredBy
        ? <span>{text(locale, "Recorded user id", "Erfasste Benutzer-ID")}: {retained.answeredBy}</span> : null}
      <ul>
        {retained.answers.map((entry) => (
          <li key={entry.question_index}>
            Q{entry.question_index + 1}. {entry.question} — {entry.answer}
          </li>
        ))}
      </ul>
    </div>
  );
}

function ClarificationQuestion({ id, label, value, fieldError, busy, onChange }: {
  id: string;
  label: string;
  value: string;
  fieldError: ReturnType<typeof answerProblemText>;
  busy: boolean;
  onChange: (value: string) => void;
}) {
  const locale = useLocale();
  const length = value.trim().length;
  return (
    <div className="work-change-plan__decision">
      <label htmlFor={id}>{label}</label>
      <textarea
        id={id}
        value={value}
        disabled={busy}
        aria-invalid={Boolean(fieldError)}
        aria-describedby={`${id}-state`}
        onChange={(event) => onChange(event.target.value)}
        placeholder={text(locale, "Your answer", "Ihre Antwort")}
      />
      <span id={`${id}-state`}>
        {fieldError || (length ? text(locale, `${length} characters`, `${length} Zeichen`)
          : text(locale, "Unanswered", "Unbeantwortet"))}
      </span>
    </div>
  );
}

function ClarificationForm({ plan, draft, check, busy, setAnswer, submit }: {
  plan: WorkChangePlan;
  draft: string[];
  check: DraftCheck;
  busy: boolean;
  setAnswer: (index: number, value: string) => void;
  submit: () => Promise<void>;
}) {
  const locale = useLocale();
  const totalProblem = answersTotalProblemText(locale, check);
  return (
    <div data-testid="clarification-answers">
      <p>
        {text(locale,
          "Answer what you can. Unanswered questions stay open, and the revised version still needs review before execution.",
          "Beantworten Sie, was Sie können. Unbeantwortete Fragen bleiben offen, und die überarbeitete Version muss vor der Ausführung geprüft werden.")}
      </p>
      {plan.open_questions.map((question, index) => (
        <ClarificationQuestion
          key={index}
          id={`plan-${plan.id}-answer-${index}`}
          label={`Q${index + 1}. ${question}`}
          value={draft[index] || ""}
          fieldError={answerProblemText(locale, check, index)}
          busy={busy}
          onChange={(value) => setAnswer(index, value)}
        />
      ))}
      {totalProblem ? <p role="alert">{totalProblem}</p> : null}
      <div className="work-change-plan__versions">
        <span>
          {text(locale, `${check.answers.length} of ${plan.open_questions.length} answered`,
            `${check.answers.length} von ${plan.open_questions.length} beantwortet`)}
          {check.unanswered.length
            ? ` · ${text(locale, "unanswered", "offen")}: ${check.unanswered.map((index) => `Q${index + 1}`).join(", ")}` : ""}
        </span>
        <button
          type="button"
          className="work-area__button is-active"
          disabled={busy || !check.payload}
          onClick={() => void submit()}
        >
          {busy ? text(locale, "Working...", "In Arbeit...")
            : text(locale, `Generate v${plan.version + 1} from answers`, `v${plan.version + 1} aus Antworten erstellen`)}
        </button>
      </div>
    </div>
  );
}

type AnswerHandler = (
  plan: WorkChangePlan,
  payload: { expected_latest_version: number; answers: ClarificationAnswer[] },
) => Promise<ClarificationAnswerResult>;

async function submitAnswers(ctx: {
  plan: WorkChangePlan;
  drafts: Record<string, string[]>;
  busy: boolean;
  sending: MutableRefObject<boolean>;
  onAnswer: AnswerHandler;
  setErrors: Dispatch<SetStateAction<Record<string, string>>>;
  setDrafts: Dispatch<SetStateAction<Record<string, string[]>>>;
}) {
  const { plan, drafts, busy, sending, onAnswer, setErrors, setDrafts } = ctx;
  // The request is bound to the version shown when it was sent.
  const target = plan;
  const payload = checkClarificationDraft(target, drafts[target.id] || []).payload;
  if (busy || sending.current || !payload) return;
  sending.current = true;
  setErrors((previous) => without(previous, target.id));
  try {
    const result = await onAnswer(target, payload);
    if (result.ok) setDrafts((previous) => without(previous, target.id));
    else setErrors((previous) => ({ ...previous, [target.id]: result.message }));
  } finally {
    sending.current = false;
  }
}

// `waiting`: the questions are still open, but this person may not answer them.
function ClosedQuestions({ plan, newest, waiting }: { plan: WorkChangePlan; newest: WorkChangePlan | null; waiting: boolean }) {
  const locale = useLocale();
  return (
    <>
      <ul>
        {plan.open_questions.map((question, index) => <li key={index}>{question}</li>)}
      </ul>
      <p className="work-detail__empty">
        {waiting ? text(locale, "Waits for someone who may answer these questions.",
          "Wartet auf jemanden, der diese Fragen beantworten darf.")
          : newest && newest.id !== plan.id
            ? text(locale, `Only the newest version can be answered (v${newest.version}).`,
              `Nur die neueste Version kann beantwortet werden (v${newest.version}).`)
            : text(locale, "This version is decided; its questions can no longer be answered.",
              "Diese Version ist entschieden; ihre Fragen können nicht mehr beantwortet werden.")}
      </p>
    </>
  );
}

function UnsentAnswers({ plan, check }: { plan: WorkChangePlan; check: DraftCheck }) {
  const locale = useLocale();
  return (
    <div className="work-change-plan__delta" data-testid="clarification-unsent">
      <strong>
        {text(locale, `Your unsent answers for v${plan.version} are kept`,
          `Ihre nicht gesendeten Antworten zu v${plan.version} bleiben erhalten`)}
      </strong>
      <ul>
        {check.answers.map((entry) => (
          <li key={entry.question_index}>Q{entry.question_index + 1}. {entry.answer}</li>
        ))}
      </ul>
    </div>
  );
}

// The open questions of the selected plan version. The newest open version can be answered
// question by question; the request is bound to that exact version. Answers are kept per version in
// this component while it is mounted: switching versions, a failed request or a version that was
// replaced meanwhile never sends or drops them silently. A revised version shows the answers it was
// generated from.
export function WorkPlanClarificationAnswers({
  plan,
  newest,
  busy,
  onAnswer,
}: {
  plan: WorkChangePlan;
  newest: WorkChangePlan | null;
  busy: boolean;
  onAnswer: AnswerHandler;
}) {
  const locale = useLocale();
  const [drafts, setDrafts] = useState<Record<string, string[]>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const sending = useRef(false);
  const retained = retainedClarification(plan);
  const canManage = useCanManageWork();
  const open = isAnswerable(plan, newest);
  const answerable = open && canManage;
  const draft = drafts[plan.id] || [];
  const check = checkClarificationDraft(plan, draft);
  const unsent = !answerable && check.answers.length > 0;

  function setAnswer(index: number, value: string) {
    setDrafts((previous) => {
      const next = [...(previous[plan.id] || [])];
      next[index] = value;
      return { ...previous, [plan.id]: next };
    });
  }

  async function submit() {
    await submitAnswers({ plan, drafts, busy, sending, onAnswer, setErrors, setDrafts });
  }

  return (
    <>
      {retained ? <RetainedAnswers retained={retained} /> : null}

      {plan.open_questions.length === 0
        ? <p>{text(locale, "No open clarification questions.", "Keine offenen Fragen.")}</p> : null}

      {plan.open_questions.length > 0 && !answerable ? <ClosedQuestions plan={plan} newest={newest} waiting={open} /> : null}

      {unsent ? <UnsentAnswers plan={plan} check={check} /> : null}

      {answerable ? (
        <ClarificationForm plan={plan} draft={draft} check={check} busy={busy} setAnswer={setAnswer} submit={submit} />
      ) : null}

      {errors[plan.id] !== undefined ? <p className="work-detail__empty" role="alert">{clarificationProblemText(locale, errors[plan.id])}</p> : null}
    </>
  );
}
