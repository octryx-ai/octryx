import { useLocale } from "../../../i18n/index";
// The project scope of the guided Jira form: only listed projects, or all of them after an explicit confirmation.
import { FieldError } from "./ConnectorCredentialInput";
import {
  JIRA_DRAFT_CONFIRM_ALL,
  JIRA_DRAFT_SCOPE,
  JIRA_PROJECTS_FIELD,
  projectsDisplayText,
} from "./jiraConnectorSetupModel";
import type { JiraFieldError, JiraSetupView } from "./jiraConnectorSetupModel";

type ScopeDetailProps = {
  draft: Record<string, string>;
  view: JiraSetupView;
  set: (field: string, value: string) => void;
  // The error to show for a field now, if any.
  shown: (field: string) => JiraFieldError | null;
};

type JiraProjectScopeFieldsProps = ScopeDetailProps & {
  configured: boolean;
  id: (field: string) => string;
};

export function JiraProjectScopeFields({ configured, draft, view, set, id, shown }: JiraProjectScopeFieldsProps) {
  const locale = useLocale();
  return (
    <div className="connector-field connector-setup__group" role="radiogroup" aria-labelledby={`${id(JIRA_DRAFT_SCOPE)}-label`}>
      <span id={`${id(JIRA_DRAFT_SCOPE)}-label`} className="connector-field__label">{locale === "de" ? "Projektzugriff" : "Project access"}</span>
      <span className="admin-panel__hint">
        {view.storedProjects
          ? `Currently saved: only ${view.storedProjects.join(", ")}.`
          : configured
            ? "Currently saved: no project restriction (all projects this account can access)."
            : "Nothing saved yet."}
      </span>
      <div className="connector-setup__options">
        <label className="connector-setup__option">
          <input type="radio" name={id(JIRA_DRAFT_SCOPE)} value="restricted" checked={view.scope === "restricted"}
            onChange={() => set(JIRA_DRAFT_SCOPE, "restricted")} />
          <span className="connector-setup__option-text">
            <strong>{locale === "de" ? "Nur diese Projekte" : "Only these projects"}</strong><span className="ds-sr-only">{locale === "de" ? " · Agenten erreichen nur die aufgeführten Jira-Projekte." : " · agents can reach only the listed Jira projects."}</span>
          </span>
        </label>
        <label className="connector-setup__option">
          <input type="radio" name={id(JIRA_DRAFT_SCOPE)} value="all" checked={view.scope === "all"}
            onChange={() => set(JIRA_DRAFT_SCOPE, "all")} />
          <span className="connector-setup__option-text">
            <strong>{locale === "de" ? "Alle für dieses Konto zugänglichen Projekte" : "All projects this account can access"}</strong><span className="ds-sr-only">{locale === "de" ? " · keine Projektbeschränkung." : " · no project restriction."}</span>
          </span>
        </label>
      </div>
      {view.scope === "restricted" ? (
        <JiraProjectKeysField inputId={id(JIRA_PROJECTS_FIELD)} draft={draft} view={view} set={set} shown={shown} />
      ) : view.broadening ? (
        <JiraBroadeningConfirmation draft={draft} view={view} set={set} shown={shown} />
      ) : null}
    </div>
  );
}

function JiraProjectKeysField({ inputId, draft, view, set, shown }: ScopeDetailProps & { inputId: string }) {
  const locale = useLocale();
  const error = shown(JIRA_PROJECTS_FIELD);
  return (
    <>
      <label className="connector-field__label" htmlFor={inputId}>{locale === "de" ? "Projektschlüssel" : "Project keys"}</label>
      <textarea
        id={inputId}
        className={`connector-field__input connector-field__input--textarea${error ? " security-field--error" : ""}`}
        value={projectsDisplayText(draft[JIRA_PROJECTS_FIELD])}
        onChange={(event) => set(JIRA_PROJECTS_FIELD, event.target.value)}
        placeholder={"One project key per line\nPROJ1\nPROJ2"}
        rows={4}
        spellCheck={false}
        aria-invalid={Boolean(error)}
      />
      {/* A preview of the unsaved draft, shown only while every entry is a valid key. */}
      {view.projects.keys.length && !view.projects.invalid.length ? (
        <span className="admin-panel__hint">{locale === "de" ? "Wird gespeichert als: " : "Will save as: "}{view.projects.keys.join(", ")}</span>
      ) : null}
      <FieldError error={error} />
    </>
  );
}

function JiraBroadeningConfirmation({ draft, view, set, shown }: ScopeDetailProps) {
  const locale = useLocale();
  return (
    <>
      <span className="security-field-hint security-field-hint--attention">
        {locale === "de" ? "Beim Speichern entfällt die Beschränkung auf " : "Saving removes the restriction to "}{view.storedProjects?.join(", ")}{locale === "de" ? ": Agenten erreichen dann alle für dieses Konto zugänglichen Projekte." : ": agents can then reach every project this account can access."}
      </span>
      <label className="connector-setup__option">
        <input
          type="checkbox"
          checked={draft[JIRA_DRAFT_CONFIRM_ALL] === "true"}
          onChange={(event) => set(JIRA_DRAFT_CONFIRM_ALL, event.target.checked ? "true" : "false")}
        />
        <span className="connector-setup__option-text">{locale === "de" ? "Ich bestätige, dass die Projektbeschränkung aufgehoben wird." : "I confirm removing the project restriction."}</span>
      </label>
      <FieldError error={shown(JIRA_DRAFT_CONFIRM_ALL)} />
    </>
  );
}
