import { Suspense, useCallback, useState } from "react";
import type { ComponentType } from "react";

import type { CedarEditorProps } from "./CedarPolicyEditor";
import type { LiveIssue } from "./cedarValidation";
import { savePolicy, validatePolicies } from "./policyEngineApi";
import { readIssues, refusalText } from "../../../features/policyEngine/policyEngineVersions";
import type { PolicyIssue } from "../../../features/policyEngine/policyEngineVersions";
import type { EditTarget, PolicyView } from "../../../features/policyEngine/policyCatalogModel";
import { getLocale, text as t, useLocale } from "../../../i18n/index";
import { liveText } from "./useCedarSet";
import { draftTargetText } from "./usePolicyBuilder";

export type CedarSession = { text: string; originalId: string | null; isNew: boolean; title: string };

const idOf = (text: string) => /@id\(\s*"((?:[^"\\]|\\.)*)"\s*\)/.exec(text)?.[1] ?? "";

// The statement being written, what the checks say about it, and its save into the draft.
function useCedarStatement(session: CedarSession, target: EditTarget | null, onSaved: (message: string) => Promise<void>) {
  const [text, setText] = useState(session.text);
  const [showDiff, setShowDiff] = useState(false);
  const [issues, setIssues] = useState<PolicyIssue[]>([]);
  const [live, setLive] = useState<LiveIssue[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const onLiveIssues = useCallback((next: LiveIssue[] | null) => setLive(next), []);
  const policyId = idOf(text);

  const edit = (next: string) => {
    setText(next);
    setIssues([]);
  };

  const save = async () => {
    if (!target) return;
    setBusy(true);
    setProblem(null);
    try {
      const answer = await validatePolicies(text) as { valid?: unknown };
      const found = readIssues(answer);
      setIssues(found);
      if (answer.valid !== true) {
        setProblem(t(getLocale(), "The server refuses this policy.", "Der Server lehnt diese Richtlinie ab."));
        return;
      }
      await savePolicy(target.version, session.originalId ?? policyId, { cedar: text, create: session.isNew }, target.digest);
      await onSaved(t(getLocale(), `Saved "${policyId}" to the draft as hand-written Cedar; the saved test cases ran against it.`,
        `„${policyId}“ als handgeschriebener Cedar-Code im Entwurf gespeichert und mit den gespeicherten Testfällen getestet.`));
    } catch (error) {
      setProblem(refusalText(error));
    } finally {
      setBusy(false);
    }
  };

  return { text, edit, showDiff, setShowDiff, issues, live, onLiveIssues, busy, problem, policyId, save };
}

function CedarEditorHeader({ title, target, saveDisabled, onCancel, onSave }: {
  title: string;
  target: EditTarget | null;
  saveDisabled: boolean;
  onCancel: () => void;
  onSave: () => void;
}) {
  const locale = useLocale();
  return (
    <div className="policies__flex-between">
      <div className="policies__row">
        <button type="button" className="admin-panel__action-btn" data-testid="policy-cedar-back" onClick={onCancel}>{t(locale, "← Policies", "← Richtlinien")}</button>
        <span className="admin-panel__title">{title}</span>
        <span className="work-badge work-badge--neutral">{t(locale, "Hand-written", "Handgeschrieben")}</span>
        <span className="work-badge work-badge--attention">{draftTargetText(target, locale)}</span>
      </div>
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="policy-cedar-save"
        disabled={saveDisabled} onClick={onSave}>{t(locale, "Save to draft", "Im Entwurf speichern")}</button>
    </div>
  );
}

// What the browser found while typing, then what the server said on save.
function CedarFindings({ live, issues, problem }: { live: LiveIssue[] | null; issues: PolicyIssue[]; problem: string | null }) {
  const locale = useLocale();
  return (
    <>
      <p className="admin-panel__hint" data-testid="policy-cedar-live">{liveText(live, locale)}</p>
      {issues.length ? (
        <ul className="workspace-classification__message" role="alert" data-testid="policy-cedar-issues">
          {issues.map((item, index) => <li key={`${item.policyId}-${index}`}>{item.policyId ? `${item.policyId}: ` : ""}{item.message}</li>)}
        </ul>
      ) : null}
      {problem ? <p className="workspace-classification__message" role="alert" data-testid="policy-cedar-problem">{problem}</p> : null}
    </>
  );
}

// One hand-written policy in the dark Cedar editor: what the builder cannot express (OR across
// steps, nested logic). The server checks the statement, saves it into the draft (policy-level save, If-Match) and
// runs the saved test cases. A builder policy converted with "Edit as Cedar…" arrives here without @builder.
export function PolicyCedarEditor({ editor: EditorComponent, schema, session, view, onCancel, onSaved }: {
  editor: ComponentType<CedarEditorProps>;
  schema: string;
  session: CedarSession;
  view: PolicyView;
  onCancel: () => void;
  onSaved: (message: string) => Promise<void>;
}) {
  const locale = useLocale();
  const target = view.editTarget;
  const statement = useCedarStatement(session, target, onSaved);
  const { text, showDiff, busy } = statement;
  const unchanged = text === session.text && !session.isNew;

  return (
    <div className="policies__pane" data-testid="policy-cedar-editor">
      <CedarEditorHeader title={session.title} target={target} saveDisabled={busy || !target || !statement.policyId || unchanged}
        onCancel={onCancel} onSave={() => void statement.save()} />
      <section className="admin-panel__card policies__pane">
        <p className="admin-panel__hint">{t(locale, "One ", "Ein ")}<span className="admin-policy-inline-code">forbid</span>{t(locale, " with a unique ", " mit eindeutiger ")}<span className="admin-policy-inline-code">@id</span>
          {t(locale, ". It narrows the generated baseline and always wins over it.", ". Es schränkt die generierten Grundregeln ein und hat immer Vorrang.")}</p>
        {!session.isNew ? (
          <label className="policies__row policies__src">
            <input type="checkbox" checked={showDiff} data-testid="policy-cedar-diff" onChange={(event) => statement.setShowDiff(event.target.checked)} />
            {t(locale, "Compare with the saved text", "Mit dem gespeicherten Text vergleichen")}
          </label>
        ) : null}
        <Suspense fallback={<p className="admin-panel__hint">{t(locale, "Loading the editor…", "Editor wird geladen…")}</p>}>
          <EditorComponent value={text} onChange={statement.edit} readOnly={busy || !target}
            schema={schema} original={session.text} showDiff={showDiff} onLiveIssues={statement.onLiveIssues} />
        </Suspense>
        <CedarFindings live={statement.live} issues={statement.issues} problem={statement.problem} />
      </section>
    </div>
  );
}
