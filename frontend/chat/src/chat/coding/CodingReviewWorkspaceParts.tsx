// Parts of the file review workspace: the editor, the feedback context and the form. The file list is in changes/.
import type { Dispatch, SetStateAction } from "react";
import { DiffEditor, Editor } from "@monaco-editor/react";

import type { WorkAgentFeedbackContext, WorkCodingReviewEvent, WorkCodingReviewEventType } from "../work/workCodingReviewTypes";
import type { WorkChangeUnit } from "../work/workPullRequestTypes";
import { text, useLocale, type Locale } from "../../i18n/index";
import type { CodingSessionSummary } from "./codingTypes";
import type { CapturedSource } from "./codingReviewSource";
import { EVENT_TYPES, languageForPath, type ReviewFormState } from "./codingReviewWorkspaceModel";

// The editor paints itself, so the page's theme is handed to it.
function editorTheme(): "vs" | "vs-dark" {
  if (typeof document === "undefined") return "vs-dark";
  return document.documentElement?.getAttribute("data-theme") === "light" ? "vs" : "vs-dark";
}

type EditorProps = {
  session: CodingSessionSummary;
  selectedFile: string;
  // The repository of a changed file; a planned file has only its Change Unit's.
  repository: string | null;
  selectedChangeUnit: WorkChangeUnit | undefined;
  latestHumanEdit: WorkCodingReviewEvent | undefined;
  manualEdit: boolean;
  capturedSource: CapturedSource;
  // The source or edit shown was given on another revision or run than the change on screen.
  fromOtherRevision: boolean;
  modifiedContent: string;
};

function sourceBadge(locale: Locale, source: CapturedSource, hasHumanEdit: boolean): string {
  if (source.state === "missing") {
    return hasHumanEdit
      ? text(locale, "human edit visible · source not captured", "menschliche Änderung sichtbar · Quelltext nicht erfasst")
      : text(locale, "source not captured", "Quelltext nicht erfasst");
  }
  if (hasHumanEdit) return text(locale, "human edit visible", "menschliche Änderung sichtbar");
  return source.content === ""
    ? text(locale, "empty file", "leere Datei")
    : text(locale, "read only context", "schreibgeschützter Kontext");
}

export function ReviewEditor({ session, selectedFile, repository, selectedChangeUnit, latestHumanEdit, manualEdit, capturedSource,
  fromOtherRevision, modifiedContent }: EditorProps) {
  const locale = useLocale();
  // Without a captured original there is nothing to compare: a diff would present an invented empty file.
  const original = capturedSource.state === "captured" ? capturedSource.content : null;
  // The session's first repository or branch is no fact about a file whose own repository is known.
  const branch = selectedChangeUnit?.branch_name || (repository ? null : session.branches[0] || text(locale, "Branch pending", "Branch ausstehend"));
  return (
    <section aria-label={text(locale, "Review editor", "Review-Editor")}>
      <div className="coding-review__editor-toolbar">
        <div>
          <strong>{selectedFile}</strong>
          <small>
            {repository || selectedChangeUnit?.repository_name || session.repositories[0]
              || text(locale, "Repository pending", "Repository ausstehend")}
            {branch ? ` · ${branch}` : null}
          </small>
        </div>
        <span className="work-badge">
          {sourceBadge(locale, capturedSource, Boolean(latestHumanEdit))}
          {fromOtherRevision ? text(locale, " · not from this revision", " · nicht aus dieser Revision") : null}
        </span>
      </div>
      {original !== null && (latestHumanEdit || manualEdit) ? (
        <DiffEditor
          height="33rem"
          language={languageForPath(selectedFile)}
          original={original}
          modified={modifiedContent}
          theme={editorTheme()}
          options={{ readOnly: true, minimap: { enabled: false }, renderSideBySide: true, wordWrap: "on" }}
        />
      ) : (
        <Editor
          height="33rem"
          language={languageForPath(selectedFile)}
          value={modifiedContent}
          theme={editorTheme()}
          options={{ readOnly: true, minimap: { enabled: false }, wordWrap: "on" }}
        />
      )}
    </section>
  );
}

export function ReviewFeedbackContext({ feedbackContext }: { feedbackContext: WorkAgentFeedbackContext }) {
  const locale = useLocale();
  return (
    <section className="coding-review__context">
      <div className="coding-review__section-heading">
        <span>{text(locale, "Agent feedback context", "Feedback-Kontext für den Agenten")}</span>
        <strong>{feedbackContext.event_count}</strong>
      </div>
      <p>{feedbackContext.agent_instruction}</p>
      <dl>
        <dt>{text(locale, "Human edits", "Menschliche Änderungen")}</dt>
        <dd>{feedbackContext.counts.manual_edit || 0}</dd>
        <dt>{text(locale, "Comments", "Kommentare")}</dt>
        <dd>{feedbackContext.counts.inline_comment || 0}</dd>
        <dt>{text(locale, "Diagnostics", "Diagnosen")}</dt>
        <dd>{feedbackContext.counts.diagnostic || 0}</dd>
      </dl>
      {feedbackContext.constraints.length > 0 ? (
        <ul>
          {feedbackContext.constraints.map((constraint) => (
            <li key={constraint}>{constraint}</li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}

type FormProps = {
  form: ReviewFormState;
  setForm: Dispatch<SetStateAction<ReviewFormState>>;
  saving: boolean;
  error: string | null;
  canSave: boolean;
  onSave: () => void;
};

const GERMAN_TYPES: Partial<Record<WorkCodingReviewEventType, string>> = {
  inline_comment: "Kommentar", manual_edit: "Manuelle Änderung", diagnostic: "Diagnose",
};
const SEVERITIES = [["info", "Info"], ["low", "niedrig"], ["medium", "mittel"], ["high", "hoch"], ["critical", "kritisch"]] as const;

function EventTypeOptions() {
  const locale = useLocale();
  return (
    <>
      {EVENT_TYPES.map((eventType) => (
        <option key={eventType.value} value={eventType.value}>
          {text(locale, eventType.label, GERMAN_TYPES[eventType.value] ?? eventType.label)}
        </option>
      ))}
    </>
  );
}

function SeverityOptions() {
  const locale = useLocale();
  return (
    <>
      {SEVERITIES.map(([severity, german]) => (
        <option key={severity} value={severity}>
          {text(locale, severity, german)}
        </option>
      ))}
    </>
  );
}

export function ReviewFeedbackForm({ form, setForm, saving, error, canSave, onSave }: FormProps) {
  const locale = useLocale();
  return (
    <section className="coding-review__form">
      <div className="coding-review__section-heading">
        <span>{text(locale, "Capture feedback", "Feedback erfassen")}</span>
        <strong>{saving ? text(locale, "saving", "wird gespeichert") : text(locale, "ready", "bereit")}</strong>
      </div>
      <label>
        {text(locale, "Type", "Art")}
        <select
          value={form.eventType}
          onChange={(event) => setForm((current) => ({ ...current, eventType: event.target.value as WorkCodingReviewEventType }))}
        >
          <EventTypeOptions />
        </select>
      </label>
      <label>
        {text(locale, "Severity", "Schweregrad")}
        <select
          value={form.severity || "info"}
          onChange={(event) => setForm((current) => ({ ...current, severity: event.target.value as ReviewFormState["severity"] }))}
        >
          <SeverityOptions />
        </select>
      </label>
      <label>
        {text(locale, "Line", "Zeile")}
        <input
          inputMode="numeric"
          value={form.lineNumber}
          onChange={(event) => setForm((current) => ({ ...current, lineNumber: event.target.value }))}
          placeholder="Optional"
        />
      </label>
      <label>
        Feedback
        <textarea
          value={form.body}
          onChange={(event) => setForm((current) => ({ ...current, body: event.target.value }))}
          placeholder={text(locale, "What should the agent change, preserve, or explain?", "Was soll der Agent ändern, beibehalten oder erklären?")}
        />
      </label>
      {form.eventType === "manual_edit" ? (
        <label>
          {text(locale, "Human edit", "Menschliche Änderung")}
          <textarea
            value={form.updatedContent}
            onChange={(event) => setForm((current) => ({ ...current, updatedContent: event.target.value }))}
            placeholder={text(locale, "Paste the reviewer-approved replacement content.", "Den freigegebenen Ersatzinhalt einfügen.")}
          />
        </label>
      ) : null}
      {error ? <p className="coding-review__error" role="alert">{error}</p> : null}
      <button type="button" onClick={onSave} disabled={!canSave || saving}>
        {text(locale, "Save feedback", "Feedback speichern")}
      </button>
    </section>
  );
}
