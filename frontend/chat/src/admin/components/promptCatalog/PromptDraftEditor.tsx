import { useState } from "react";
import { text as t, useLocale, type Locale } from "../../../i18n/index";
import { GovernedDrawer } from "../governedRegistry/GovernedDrawer";
import { PromptRefusalBox } from "./PromptRefusalBox";
import { promptCatalogApi } from "./promptCatalogApi";
import { PromptPlaceholderList } from "./PromptPlaceholderList";
import { placeholderPreview, type ScopeRef } from "./promptCatalogModel";
import { describePromptRefusal, type PromptRefusal } from "./promptRefusals";
import type { PromptVersion } from "./promptCatalogTypes";

type Props = {
  promptKey: string;
  placeholders: string[];
  placeholderDescriptions?: Record<string, string>;
  literal?: boolean;
  scope: ScopeRef;
  // Display name of the scope ("Payments", "epic-delivery").
  scopeLabel: string;
  initialBody: string;
  onSaved: (version: PromptVersion) => void;
  onClose: () => void;
};

// Saves the draft and keeps the busy state and the server's refusal.
function useDraftSave(promptKey: string, scope: ScopeRef, onSaved: (version: PromptVersion) => void) {
  const [busy, setBusy] = useState(false);
  const [refusal, setRefusal] = useState<PromptRefusal | null>(null);

  async function save(body: string, note: string) {
    setBusy(true);
    setRefusal(null);
    try {
      onSaved(await promptCatalogApi.createDraft(promptKey, { ...scope, body, change_note: note }));
    } catch (error) {
      setRefusal(describePromptRefusal(error));
    } finally {
      setBusy(false);
    }
  }

  return { busy, refusal, save };
}

// Write a new draft version at one scope: global, a workflow or a Workspace (versions are append-only, an
// edit never changes a stored body). The closed placeholder set is shown with meanings and checked as you type;
// the server's refusal is final and shown in plain words.
export function PromptDraftEditor({
  promptKey,
  placeholders,
  placeholderDescriptions,
  literal = false,
  scope,
  scopeLabel,
  initialBody,
  onSaved,
  onClose,
}: Props) {
  const locale = useLocale();
  const [body, setBody] = useState(initialBody);
  const [note, setNote] = useState("");
  const { busy, refusal, save } = useDraftSave(promptKey, scope, onSaved);
  // A literal key (tool description) is plain text: braces are never placeholders.
  const preview = literal ? { unknown: [] as string[] } : placeholderPreview(body, placeholders);

  const footer = (
    <DraftActions
      busy={busy}
      disabled={busy || !body.trim() || preview.unknown.length > 0}
      onClose={onClose}
      onSave={() => void save(body, note)}
    />
  );

  return (
    <GovernedDrawer variant="gate" eyebrow={t(locale, "New draft version", "Neuer Entwurf")} title={promptKey} onClose={onClose} footer={footer}>
      <PromptRefusalBox refusal={refusal} />
      <span className="ws-muted" data-testid="pc-draft-scope">{scopeSentence(scope, scopeLabel, locale)}</span>
      {literal ? (
        <span className="ws-muted">{t(locale, "Served verbatim: braces are plain text, not placeholders.", "Wird wörtlich verwendet: Geschweifte Klammern sind normaler Text, keine Platzhalter.")}</span>
      ) : (
        <PromptPlaceholderList placeholders={placeholders} descriptions={placeholderDescriptions} />
      )}
      <label className="pc-field">
        <span className="pc-label">{t(locale, "Body", "Text")}</span>
        <textarea className="admin-panel__form-input pc-textarea" value={body} onChange={(event) => setBody(event.target.value)} rows={18} />
      </label>
      {preview.unknown.length ? <UnknownPlaceholders names={preview.unknown} /> : null}
      <label className="pc-field">
        <span className="pc-label">{t(locale, "Change note", "Änderungsnotiz")}</span>
        <input className="admin-panel__form-input" maxLength={500} value={note} onChange={(event) => setNote(event.target.value)} />
      </label>
    </GovernedDrawer>
  );
}

function DraftActions({ busy, disabled, onClose, onSave }: {
  busy: boolean;
  disabled: boolean;
  onClose: () => void;
  onSave: () => void;
}) {
  const locale = useLocale();
  return (
    <div className="pc-row pc-row--end">
      <button type="button" className="admin-panel__action-btn" onClick={onClose}>
        {t(locale, "Cancel", "Abbrechen")}
      </button>
      <button
        type="button"
        className="admin-panel__action-btn admin-panel__action-btn--primary"
        disabled={disabled}
        onClick={onSave}
      >
        {busy ? t(locale, "Saving…", "Wird gespeichert…") : t(locale, "Save draft", "Entwurf speichern")}
      </button>
    </div>
  );
}

function UnknownPlaceholders({ names }: { names: string[] }) {
  const locale = useLocale();
  const used = names.map((name) => `{${name}}`).join(", ");
  return (
    <div className="ws-alert ws-alert--error" role="alert">
      {t(locale,
        `This text uses ${used}, which this key does not fill in. Remove it or use one of the placeholders listed above.`,
        `Dieser Text verwendet ${used}. Dieser Schlüssel füllt das nicht aus. Entfernen Sie es oder verwenden Sie einen der oben aufgeführten Platzhalter.`)}
    </div>
  );
}

// Who gets the text once a second person approved and published it.
function scopeSentence(scope: ScopeRef, label: string, locale: Locale): string {
  const review = t(locale, "After a second person approves and publishes it", "Sobald eine zweite Person ihn freigibt und veröffentlicht");
  if (scope.scope_type === "global") {
    return t(locale, `Global. ${review}, every run without its own workflow or Workspace text uses it.`,
      `Global. ${review}, verwendet ihn jeder Lauf ohne eigenen Workflow- oder Workspace-Text.`);
  }
  if (scope.scope_type === "workflow") {
    return t(locale, `Workflow ${label}. ${review}, every run of this workflow uses it, unless its Workspace has its own text.`,
      `Workflow ${label}. ${review}, verwendet ihn jeder Lauf dieses Workflows, sofern der Workspace keinen eigenen Text hat.`);
  }
  return t(locale, `Workspace ${label}. ${review}, every run in this Workspace uses it.`,
    `Workspace ${label}. ${review}, verwendet ihn jeder Lauf in diesem Workspace.`);
}
