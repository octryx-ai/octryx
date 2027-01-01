import { Fragment, useEffect, useRef } from "react";
import type { MouseEvent } from "react";
import { formatLocaleDateTime, localTimeZone, useLocale } from "../../../i18n/index";
import { AdvancedSection } from "../../../layout/FormSection";
import type { StructuredProfileSettings } from "./structuredGraphApi";
import { findingPlace, lineLists, profileCopy } from "./StructuredProfileCopy";
import { FILE_FORMATS, FINDING_PLACES } from "./structuredProfileModel";
import type { FileRule, ProfileForm, ProfileTarget } from "./structuredProfileModel";

export type ProfileEditor = {
  editForm: (next: ProfileForm) => void;
  editJson: (next: string) => void;
  validate: () => void;
  save: () => void;
  reset: () => void;
};

// The finding that led to this field. The way back is a link: a read-only profile disables every button here.
function TargetNote({ target }: { target: ProfileTarget }) {
  const locale = useLocale();
  const note = useRef<HTMLDivElement>(null);
  useEffect(() => {
    note.current?.focus?.();
  }, [target]);
  const back = (event: MouseEvent) => {
    event.preventDefault();
    document.getElementById(target.returnId)?.focus();
  };
  return (
    <div ref={note} tabIndex={-1} className="phase20-sources__callout phase20-sources__target" data-testid="profile-target">
      <strong>{target.subject}</strong>
      <div>{findingPlace(locale, target.kind).hint}</div>
      <div><a href={`#${target.returnId}`} onClick={back}>{profileCopy(locale).back}</a></div>
    </div>
  );
}

type FormProps = { form: ProfileForm; editForm: ProfileEditor["editForm"] };

// The configuration file rules: glob, format, whether the manual documents it, and Remove; Add file rule below.
function FileRulesField({ form, editForm }: FormProps) {
  const copy = profileCopy(useLocale());
  const setRule = (index: number, rule: FileRule) =>
    editForm({ ...form, files: form.files.map((item, at) => (at === index ? rule : item)) });
  return (
    <div className="knowledge-page__block" role="group" aria-label={copy.files}>
      <strong className="knowledge-page__small">{copy.files}</strong>
      {form.files.map((rule, index) => (
        <div key={index} className="phase20-sources__fields">
          <input className="admin-panel__input" aria-label={copy.glob(index + 1)} value={rule.glob}
            onChange={(event) => setRule(index, { ...rule, glob: event.target.value })} />
          <select className="admin-panel__input" aria-label={copy.format(index + 1)} value={rule.format}
            onChange={(event) => setRule(index, { ...rule, format: event.target.value })}>
            {FILE_FORMATS.map((format) => <option key={format} value={format}>{format}</option>)}
          </select>
          <label className="admin-panel__checkbox knowledge-page__inline">
            <input type="checkbox" checked={rule.manual_documented}
              onChange={(event) => setRule(index, { ...rule, manual_documented: event.target.checked })} />
            <span>{copy.judged}</span>
          </label>
          <button type="button" className="admin-panel__action-btn" aria-label={copy.removeRule(index + 1)}
            onClick={() => editForm({ ...form, files: form.files.filter((_, at) => at !== index) })}>{copy.remove}</button>
        </div>
      ))}
      <div className="phase20-sources__actions">
        <button type="button" className="admin-panel__action-btn"
          onClick={() => editForm({ ...form, files: [...form.files, { glob: "", format: "ini", manual_documented: true }] })}>
          {copy.addRule}
        </button>
      </div>
    </div>
  );
}

function CommentPrefixesField({ form, editForm }: FormProps) {
  const copy = profileCopy(useLocale());
  return (
    <div className="knowledge-page__block" role="group" aria-label={copy.comments}>
      <div className="knowledge-page__small"><strong>{copy.comments}</strong> <span className="admin-panel__muted">{copy.commentsHint}</span></div>
      <div className="phase20-sources__fields">
        {FILE_FORMATS.map((format) => (
          <label key={format} className="admin-panel__field"><span>{format}</span>
            <input className="admin-panel__input" value={form.commentPrefixes[format] ?? ""}
              onChange={(event) => editForm({ ...form, commentPrefixes: { ...form.commentPrefixes, [format]: event.target.value } })} />
          </label>
        ))}
      </div>
    </div>
  );
}

export function ProfileHistory({ history }: { history: StructuredProfileSettings["history"] }) {
  const locale = useLocale();
  const copy = profileCopy(locale);
  return (
    <AdvancedSection label={copy.history} testId="profile-history">
      <ul>
        {history.map((item) => (
          <li key={item.revision}>
            {copy.revision(item.revision, item.reset ? copy.returned : item.profile_id ?? "—")}
            {item.created_at ? ` · ${formatLocaleDateTime(locale, item.created_at, localTimeZone(), item.created_at)}` : ""}
          </li>
        ))}
      </ul>
    </AdvancedSection>
  );
}

// The form lists, the configuration files, comment characters, ticket patterns, the JSON and the author's actions.
export function ProfileFields({ settings, form, source, busy, editor, target }: {
  settings: StructuredProfileSettings;
  form: ProfileForm;
  source: string;
  busy: boolean;
  editor: ProfileEditor;
  target: ProfileTarget | null;
}) {
  const locale = useLocale();
  const copy = profileCopy(locale);
  const { editForm } = editor;
  const noteAt = (field: keyof ProfileForm) =>
    (target && FINDING_PLACES[target.kind].field === field ? <TargetNote target={target} /> : null);
  return (
    <fieldset disabled={!settings.may_author || busy} className="knowledge-page__fieldset">
      <legend>{copy.lists}</legend>
      {lineLists(locale).map((list) => (
        <Fragment key={list.field}>
          {noteAt(list.field)}
          <label className="admin-panel__field">
            <span>{list.label} <span className="admin-panel__muted">({list.hint}; {copy.onePerLine})</span></span>
            <textarea className="admin-panel__input" rows={3} value={form[list.field] as string}
              onChange={(event) => editForm({ ...form, [list.field]: event.target.value })} />
          </label>
        </Fragment>
      ))}
      {noteAt("files")}
      <FileRulesField form={form} editForm={editForm} />
      <CommentPrefixesField form={form} editForm={editForm} />
      <label className="admin-panel__field">
        <span>{copy.tickets} <span className="admin-panel__muted">{copy.ticketsHint}</span></span>
        <textarea className="admin-panel__input" rows={3} value={form.ticketPatterns}
          onChange={(event) => editForm({ ...form, ticketPatterns: event.target.value })} />
      </label>
      <AdvancedSection label={copy.json} testId="profile-json">
        <textarea className="admin-panel__input knowledge-page__code" rows={18} spellCheck={false} value={source} aria-label={copy.json}
          onChange={(event) => editor.editJson(event.target.value)} />
      </AdvancedSection>
      {settings.may_author ? (
        <div className="phase20-sources__actions">
          <button type="button" className="admin-panel__action-btn" onClick={editor.validate}>{copy.validate}</button>
          <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" onClick={editor.save}>{copy.save}</button>
          {settings.source === "workspace" ? (
            <button type="button" className="admin-panel__action-btn" onClick={editor.reset}>{copy.reset}</button>
          ) : null}
        </div>
      ) : null}
    </fieldset>
  );
}
