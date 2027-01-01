import { RevisionStateBadge } from "../governedRegistry/GovernedDrawer";
import { PromptVersionActions } from "./PromptVersionActions";
import { PromptScopePicker } from "./PromptScopePicker";
import { formatLocaleDateTime, localTimeZone, text as t, useLocale, type Locale } from "../../../i18n/index";
import { effectiveText, scopeChoices, scopeInText, scopeKey, scopeLabel, sourceLabel, type ScopeRef } from "./promptCatalogModel";
import type { PromptDetail, PromptTemplateView, PromptVersion, PromptVersionSource } from "./promptCatalogTypes";
import type { PromptDetailModel } from "./usePromptCatalog";

type Choice = ReturnType<typeof scopeChoices>[number];
type Effective = ReturnType<typeof effectiveText> | null;

type EffectiveProps = {
  detail: PromptDetail;
  model: PromptDetailModel;
  choices: Choice[];
  scope: ScopeRef;
  setScope: (scope: ScopeRef) => void;
  chosen: Choice | undefined;
  effective: Effective;
  projectNames: Map<string, string>;
  overridden: boolean;
  onNewDraft: (base: { scope: ScopeRef; scopeLabel: string; body: string }) => void;
};

// "Text in use": the scope picker, the text a run there gets and where it comes from, and the draft actions.
export function PromptEffectiveSection({ detail, model, choices, scope, setScope, chosen, effective, projectNames, overridden, onNewDraft }: EffectiveProps) {
  const locale = useLocale();
  const target = scope.scope_type === "global" ? t(locale, "global", "Global") : chosen?.label ?? scope.scope_id;
  return (
    <div className="ws-section" data-testid="pc-effective">
      <div className="admin-panel__section-header">
        <span>{t(locale, "Text in use", "Verwendeter Text")}</span>
      </div>
      <PromptScopePicker choices={choices} value={scope} onChange={setScope} />
      {effective ? (
        <span className="pc-source" data-testid="pc-effective-source">
          {scopeIntro(scope, projectNames, locale)} {t(locale, "uses", "verwendet")} {sourceLabel(effective.scope, projectNames, locale)}
          {effective.version ? ` (v${effective.version.version})` : ""}.
        </span>
      ) : null}
      <pre className="pc-body">{effective?.body}</pre>
      {chosen && !chosen.writable ? (
        <span className="ws-muted">{readOnlyText(scope, locale)}</span>
      ) : null}
      <div className="pc-row">
        <button
          type="button"
          className="admin-panel__action-btn admin-panel__action-btn--primary"
          disabled={!chosen?.writable}
          onClick={() =>
            onNewDraft({ scope, scopeLabel: chosen?.label ?? "Global", body: effective?.body ?? detail.seed })
          }
        >
          {t(locale, `New draft for ${target}…`, `Neuer Entwurf für ${target}…`)}
        </button>
        {overridden && scope.scope_type === "global" && chosen?.writable ? (
          <button type="button" className="admin-panel__action-btn" disabled={model.busy !== null}
            onClick={() => void model.revert(detail.key)}>
            {t(locale, "Revert to shipped", "Mitgelieferten Text wiederherstellen")}
          </button>
        ) : null}
      </div>
    </div>
  );
}

// "Versions by scope": every version with its state and source; View selects it.
export function PromptVersionsTable({ versions, projectNames, selectedId, onView }: {
  versions: { template: PromptTemplateView; version: PromptVersion }[];
  projectNames: Map<string, string>;
  selectedId: string | null;
  onView: (versionId: string) => void;
}) {
  const locale = useLocale();
  return (
    <div className="ws-section">
      <div className="admin-panel__section-header">
        <span>{t(locale, "Versions by scope", "Versionen nach Geltungsbereich")}</span>
      </div>
      <table className="admin-panel__table" data-testid="pc-versions">
        <thead>
          <tr>
            <th>{t(locale, "Scope", "Geltungsbereich")}</th>
            <th>Version</th>
            <th>{t(locale, "State", "Status")}</th>
            <th>{t(locale, "Source", "Quelle")}</th>
            <th>{t(locale, "Published", "Veröffentlicht")}</th>
            <th aria-label={t(locale, "Actions", "Aktionen")} />
          </tr>
        </thead>
        <tbody>
          {versions.map(({ template, version }) => (
            <tr key={version.id}>
              <td>{scopeLabel(template, projectNames)}</td>
              <td>v{version.version}</td>
              <td>
                <RevisionStateBadge state={version.state} />
              </td>
              <td className="ws-nowrap">{promptSourceText(version.source, locale)}</td>
              <td className="admin-panel__cell--muted">{formatLocaleDateTime(locale, version.published_at, localTimeZone())}</td>
              <td>
                <button
                  type="button"
                  className="admin-panel__action-btn"
                  disabled={selectedId === version.id}
                  onClick={() => onView(version.id)}
                >
                  {t(locale, "View", "Anzeigen")}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

type VersionPanelProps = {
  model: PromptDetailModel;
  template: PromptTemplateView;
  version: PromptVersion;
  label: string;
  writable: boolean;
  currentUserId?: string;
  onDraftFrom: () => void;
};

export function VersionPanel({ model, template, version, label, writable, currentUserId, onDraftFrom }: VersionPanelProps) {
  const locale = useLocale();
  const kind = scopeInText(template.scope_type, locale);
  return (
    <div className="ws-section" data-testid="pc-version">
      <div className="admin-panel__section-header">
        <span>
          {label} · v{version.version} · {promptSourceText(version.source, locale)}
        </span>
        <RevisionStateBadge state={version.state} />
      </div>
      <span className="ws-muted">
        Digest <code className="ws-mono">{version.digest}</code>
        {version.change_note ? ` · ${version.change_note}` : ""}
      </span>
      <pre className="pc-body">{version.body}</pre>
      <PromptVersionActions key={version.id} model={model} version={version} currentUserId={currentUserId} />
      {writable ? (
        <div className="pc-row">
          <button type="button" className="admin-panel__action-btn" onClick={onDraftFrom}>
            {t(locale, `New draft from v${version.version} (${kind})`, `Neuer Entwurf aus v${version.version} (${kind})`)}
          </button>
        </div>
      ) : null}
    </div>
  );
}

function scopeIntro(scope: ScopeRef, names: Map<string, string>, locale: Locale): string {
  if (scope.scope_type === "global") {
    return t(locale, "A run without its own workflow or Workspace text", "Ein Lauf ohne eigenen Workflow- oder Workspace-Text");
  }
  const where = `${scopeInText(scope.scope_type, locale)} ${names.get(scopeKey(scope)) ?? scope.scope_id}`;
  return t(locale, `A run in ${where}`, `Ein Lauf in ${where}`);
}

function readOnlyText(scope: ScopeRef, locale: Locale): string {
  if (scope.scope_type === "global") {
    return t(locale, "Only a platform admin changes the global text; pick your workflow or Workspace.",
      "Den globalen Text ändert nur die Plattform-Administration. Wählen Sie Ihren Workflow oder Workspace.");
  }
  if (scope.scope_type === "workflow") {
    return t(locale, "Only the workflow's creator or a platform admin changes its texts.",
      "Diese Texte ändert nur, wer den Workflow erstellt hat, oder die Plattform-Administration.");
  }
  return t(locale, "Only an owner or admin of this Workspace changes its texts.",
    "Diese Texte ändern nur Personen mit Eigentümer- oder Admin-Rolle in diesem Workspace.");
}

const GERMAN_SOURCES: Record<PromptVersionSource, string> = { seed: "mitgeliefert", admin: "eigener Text" };

function promptSourceText(source: PromptVersionSource, locale: Locale): string {
  return t(locale, source, GERMAN_SOURCES[source] ?? source);
}
