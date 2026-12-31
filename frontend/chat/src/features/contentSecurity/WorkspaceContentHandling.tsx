import { useEffect, useState } from "react";

import { text, useLocale } from "../../i18n/index";
import { readJson } from "../format/adminPanelHelpers";
import { handlingText } from "./contentHandlingGerman";
import {
  ACTION_EXPLANATIONS, DEFAULT_CHOICE, NO_ALIASES_TEXT, READ_ONLY_TEXT, actionText, aliasBody, aliasProblem, aliasText,
  choiceBody, choicePreviewLines, choiceProblem, choiceUnchanged, contentHandlingLoadErrorText, defaultOptionText,
  effectiveText, initialChoice, readContentHandling, readHandlingKind, shippedDefaultText, surfaceDefaultLines,
} from "./workspaceContentHandlingModel";
import type { ContentHandling, HandlingChoice, HandlingKind } from "./workspaceContentHandlingModel";
import { NerLanguages } from "./NerLanguages";
import { offeredKind } from "./nerLanguagesModel";
import type { NerSetting } from "./nerLanguagesModel";
import { SaveMessage } from "./SaveMessage";
import type { SaveOutcome } from "./SaveMessage";

const path = (workspaceId: string) => `/api/v1/workspaces/${encodeURIComponent(workspaceId)}/content-handling`;

// The Workspace's one governance alias: where every reroute / mask_reroute kind is sent.
function GovernanceAlias({ workspaceId, data, onSaved }: {
  workspaceId: string; data: ContentHandling; onSaved: (alias: string | null) => void;
}) {
  const locale = useLocale();
  const [alias, setAlias] = useState<string | null>(data.governanceAlias);
  const [saving, setSaving] = useState(false);
  const [outcome, setOutcome] = useState<SaveOutcome>(null);
  const problem = alias === data.governanceAlias ? null : aliasProblem(alias, data, locale);

  const save = async () => {
    setSaving(true);
    setOutcome(null);
    try {
      const saved = await readJson<{ governance_alias?: unknown }>(`${path(workspaceId)}/governance-alias`, {
        method: "PUT", body: JSON.stringify(aliasBody(alias)),
      });
      const stored = typeof saved?.governance_alias === "string" ? saved.governance_alias : null;
      onSaved(stored);
      setAlias(stored);
      setOutcome({ ok: true });
    } catch (error) {
      setOutcome({ ok: false, error });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div data-testid="content-handling-governance">
      <span className="workspace-classification__heading">{handlingText(locale, "Governance alias")}</span>
      <p className="admin-panel__hint">{handlingText(locale, "Reroute and Mask and reroute send the content to this one governed alias.")}</p>
      <p data-testid="content-handling-governance-alias">{aliasText(data.governanceAlias, locale)}</p>
      {data.canEdit && !data.governanceAliases.length ? (
        <p className="admin-panel__hint" data-testid="content-handling-no-aliases">{handlingText(locale, NO_ALIASES_TEXT)}</p>
      ) : null}
      {data.canEdit && (data.governanceAliases.length || data.governanceAlias) ? (
        <>
          <select className="admin-panel__input" value={alias ?? ""} aria-label={handlingText(locale, "Governance alias")}
            data-testid="content-handling-alias" disabled={saving} onChange={(event) => setAlias(event.target.value || null)}>
            <option value="">{handlingText(locale, "No governance alias")}</option>
            {data.governanceAliases.map((item) => <option key={item.alias} value={item.alias}>{item.label}</option>)}
          </select>
          {" "}
          <button type="button" className="admin-panel__action-btn" data-testid="content-handling-alias-save"
            disabled={saving || problem !== null || alias === data.governanceAlias} onClick={() => { void save(); }}>
            {handlingText(locale, saving ? "Saving…" : "Save")}
          </button>
          {problem ? <p className="admin-panel__hint" data-testid="content-handling-alias-problem">{problem}</p> : null}
        </>
      ) : null}
      <SaveMessage outcome={outcome} testId="content-handling-alias-message" />
    </div>
  );
}

function KindEditor({ workspaceId, kind, data, onSaved }: {
  workspaceId: string; kind: HandlingKind; data: ContentHandling; onSaved: (kind: HandlingKind) => void;
}) {
  const locale = useLocale();
  const [choice, setChoice] = useState<HandlingChoice>(() => initialChoice(kind));
  const [saving, setSaving] = useState(false);
  const [outcome, setOutcome] = useState<SaveOutcome>(null);
  const problem = choiceProblem(choice, data, kind.kind, data.ner, locale);
  const preview = choiceUnchanged(choice, kind) ? [] : choicePreviewLines(choice, kind, locale);

  const save = async () => {
    setSaving(true);
    setOutcome(null);
    try {
      const saved = readHandlingKind(await readJson<unknown>(`${path(workspaceId)}/${encodeURIComponent(kind.kind)}`, {
        method: "PUT", body: JSON.stringify(choiceBody(choice)),
      }));
      if (!saved) throw new Error("the server's answer was not a content kind");
      onSaved(saved);
      setChoice(initialChoice(saved));
      setOutcome({ ok: true });
    } catch (error) {
      setOutcome({ ok: false, error });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div data-testid={`content-handling-edit-${kind.kind}`}>
      <select className="admin-panel__input" value={choice} aria-label={text(locale, `Action for ${kind.label}`, `Aktion für ${kind.label}`)}
        data-testid={`content-handling-action-${kind.kind}`} disabled={saving}
        onChange={(event) => setChoice(event.target.value)}>
        <option value={DEFAULT_CHOICE}>{defaultOptionText(kind, locale)}</option>
        {data.actions.map((action) => <option key={action} value={action}>{actionText(action, locale)}</option>)}
      </select>
      {" "}
      <button type="button" className="admin-panel__action-btn" data-testid={`content-handling-save-${kind.kind}`}
        disabled={saving || problem !== null || choiceUnchanged(choice, kind)} onClick={() => { void save(); }}>
        {handlingText(locale, saving ? "Saving…" : "Save")}
      </button>
      {problem ? <p className="admin-panel__hint" data-testid={`content-handling-problem-${kind.kind}`}>{problem}</p> : null}
      {preview.length ? (
        <ul className="admin-panel__hint" data-testid={`content-handling-preview-${kind.kind}`}>
          {preview.map((line) => <li key={line}>{line}</li>)}
        </ul>
      ) : null}
      <SaveMessage outcome={outcome} testId={`content-handling-message-${kind.kind}`} />
    </div>
  );
}

// Where the kind's action in effect acts otherwise (e.g. a reroute refused on a ChatGPT seat).
function SurfaceLines({ kind }: { kind: HandlingKind }) {
  const lines = surfaceDefaultLines(kind, useLocale());
  if (!lines.length) return null;
  return (
    <ul className="admin-panel__hint" data-testid={`content-handling-surfaces-${kind.kind}`}>
      {lines.map((line) => <li key={line}>{line}</li>)}
    </ul>
  );
}

function ContentKindsTable({ workspaceId, data, onSaved }: {
  workspaceId: string; data: ContentHandling; onSaved: (kind: HandlingKind) => void;
}) {
  const locale = useLocale();
  return (
    <div className="work-table-wrap">
      <table className="work-table" data-testid="content-handling-kinds">
        <thead>
          <tr>
            <th>{handlingText(locale, "Content kind")}</th>
            <th>{handlingText(locale, "In effect")}</th>
            <th>{handlingText(locale, "Shipped default")}</th>
            {data.canEdit ? <th>{handlingText(locale, "Change")}</th> : null}
          </tr>
        </thead>
        <tbody>
          {data.kinds.filter((kind) => offeredKind(kind, data.ner)).map((kind) => (
            <tr key={kind.kind} data-testid={`content-handling-kind-${kind.kind}`}>
              <td>{kind.label}</td>
              <td>
                {effectiveText(kind, data.governanceAlias, locale)}
                {kind.isDefault ? (
                  <> <span className="work-badge work-badge--neutral" data-testid="content-handling-default">{handlingText(locale, "default")}</span></>
                ) : null}
                <SurfaceLines kind={kind} />
              </td>
              <td data-testid={`content-handling-shipped-${kind.kind}`}>{shippedDefaultText(kind, locale)}</td>
              {data.canEdit ? (
                <td><KindEditor workspaceId={workspaceId} kind={kind} data={data} onSaved={onSaved} /></td>
              ) : null}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function FixedRules({ points }: { points: ContentHandling["fixed"] }) {
  const locale = useLocale();
  if (!points.length) return null;
  return (
    <>
      <span className="workspace-classification__heading">{handlingText(locale, "Always applied (not changeable)")}</span>
      <ul className="workspace-classification__lines" data-testid="content-handling-fixed">
        {points.map((point) => (
          <li key={point.surface}>
            {point.label}
            <ul>
              {point.rules.map((rule) => <li key={rule.rule}>{rule.label}: {actionText(rule.action, locale)}, {text(locale, "always", "immer")}</li>)}
            </ul>
          </li>
        ))}
      </ul>
    </>
  );
}

// Agents → Governance → Policy, "Sensitive content handling": per content kind the action in effect on model calls
// of this Workspace (with a "default" marker) and where it acts otherwise (per enforcement point), the shipped default,
// the fixed rules, and the Workspace's one governance alias every rerouting kind is sent to. Workspace admins and
// owners (the server's `can_edit`) change the alias and one kind at a time; everyone else reads it.
export function WorkspaceContentHandling({ workspaceId }: { workspaceId: string }) {
  const locale = useLocale();
  const [data, setData] = useState<ContentHandling | null>(null);
  const [problem, setProblem] = useState<{ error: unknown } | "unreadable" | null>(null);

  useEffect(() => {
    let current = true;
    setData(null);
    setProblem(null);
    readJson<unknown>(path(workspaceId))
      .then((payload) => {
        if (!current) return;
        const read = readContentHandling(payload);
        setData(read);
        if (!read) setProblem("unreadable");
      })
      .catch((error) => { if (current) setProblem({ error }); });
    return () => { current = false; };
  }, [workspaceId]);

  const replaceKind = (saved: HandlingKind) =>
    setData((before) => before && { ...before, kinds: before.kinds.map((kind) => (kind.kind === saved.kind ? saved : kind)) });
  const replaceAlias = (alias: string | null) => setData((before) => before && { ...before, governanceAlias: alias });
  const replaceNer = (ner: NerSetting) => setData((before) => before && { ...before, ner });
  const heading = handlingText(locale, "Sensitive content handling");

  return (
    <section className="admin-panel__card workspace-classification" aria-label={heading} data-testid="content-handling">
      <span className="workspace-classification__heading">{heading}</span>
      {problem ? (
        <p className="work-area__error" role="alert" data-testid="content-handling-error">
          {problem === "unreadable" ? handlingText(locale, "The server's answer was not a content handling setting.")
            : contentHandlingLoadErrorText(problem.error, locale)}
        </p>
      ) : !data ? <p className="admin-panel__hint" role="status">{handlingText(locale, "Loading the sensitive content handling…")}</p> : (
        <>
          <p className="admin-panel__hint">
            {handlingText(locale, "What happens when a model call in this Workspace contains sensitive content.")}
          </p>
          <ul className="workspace-classification__lines" data-testid="content-handling-explanations">
            {ACTION_EXPLANATIONS.map((line) => <li key={line.action}>{handlingText(locale, line.text)}</li>)}
          </ul>
          <GovernanceAlias workspaceId={workspaceId} data={data} onSaved={replaceAlias} />
          {data.ner.installed.length ? (
            <NerLanguages path={path(workspaceId)} ner={data.ner} kinds={data.kinds} canEdit={data.canEdit} onSaved={replaceNer} />
          ) : null}
          <ContentKindsTable workspaceId={workspaceId} data={data} onSaved={replaceKind} />
          <FixedRules points={data.fixed} />
          {data.canEdit ? null : <p className="admin-panel__hint" data-testid="content-handling-read-only">{handlingText(locale, READ_ONLY_TEXT)}</p>}
        </>
      )}
    </section>
  );
}
