import type { ProjectOption } from "../../../chatOptionTypes";
import type {
  ResearchPolicyProfile,
  ResearchPolicyVersion,
  WorkspaceResearchPolicyPayload,
} from "../../types/researchPolicyTypes";
import { ChooseWorkspaceLine } from "../../../features/workspace/ChooseWorkspaceLine";
import { text as t, useLocale } from "../../../i18n/index";
import { diagnosticsWords, effectiveSourceWords, researchProfileSummary } from "./researchProfileSummary";

type ResearchWorkspaceAssignmentProps = {
  projects: ProjectOption[];
  selectedProjectId: string;
  workspacePolicy: WorkspaceResearchPolicyPayload | null;
  publishedVersions: Array<{ profile: ResearchPolicyProfile; version: ResearchPolicyVersion }>;
  saving: boolean;
  onAssign: (profileVersionId: string) => void;
  onClear: () => void;
};

function AssignedProfileField({
  assignedVersionId,
  publishedVersions,
  saving,
  onAssign,
}: Pick<ResearchWorkspaceAssignmentProps, "publishedVersions" | "saving" | "onAssign"> & { assignedVersionId: string }) {
  const locale = useLocale();
  return (
    <div className="admin-form-field">
      <label className="admin-form-field__label" htmlFor="research-assignment-version">
        {t(locale, "Assigned profile", "Zugewiesenes Profil")}
      </label>
      <select
        id="research-assignment-version"
        className="admin-panel__input"
        value={assignedVersionId}
        disabled={saving}
        onChange={(e) => {
          if (e.target.value) onAssign(e.target.value);
        }}
      >
        <option value="">{t(locale, "Use default deep research policy", "Standardrichtlinie für die Tiefenrecherche verwenden")}</option>
        {publishedVersions.map(({ profile, version }) => (
          <option key={version.id} value={version.id}>
            {profile.name} · v{version.version}
          </option>
        ))}
      </select>
    </div>
  );
}

// Which research profile a workspace uses. The workspace comes from the shared
// active workspace (the one switch at the head of the rail);
// this page has no select of its own. The research websites
// themselves live under Knowledge; the page help links them (no hint text).
export function ResearchWorkspaceAssignment({
  projects,
  selectedProjectId,
  workspacePolicy,
  publishedVersions,
  saving,
  onAssign,
  onClear,
}: ResearchWorkspaceAssignmentProps) {
  const assignedVersionId =
    workspacePolicy?.assignment?.assignment_status === "active"
      ? workspacePolicy.assignment.profile_version_id
      : "";
  const effective = workspacePolicy?.effective_policy;
  const locale = useLocale();

  return (
    <>
      <div className="admin-panel__section-header" style={{ marginTop: "1.5rem" }}>
        <span>{t(locale, "Workspace assignment", "Zuweisung zum Arbeitsbereich")}</span>
      </div>
      {!selectedProjectId ? (
        <ChooseWorkspaceLine projects={projects} locale={locale}
          purpose={t(locale, "to see and change its research profile", "um sein Rechercheprofil zu sehen und zu ändern")} />
      ) : (
        <div className="admin-card research-assignment">
          <p className="research-assignment__effective">
            {t(locale, "In effect:", "Es gilt:")} <strong>{effective?.profile_name || t(locale, "Default policy", "Standardrichtlinie")}</strong>
            {effective?.version ? ` · v${effective.version}` : ""}
            <span className="admin-panel__cell--muted">
              {" "}
              · {effectiveSourceWords(effective?.source, locale)}
              {diagnosticsWords(workspacePolicy?.diagnostics.status, locale)}
            </span>
          </p>
          <p className="admin-panel__hint">
            {t(locale, "Allows:", "Erlaubt:")} {researchProfileSummary(effective?.spec, locale)}
          </p>
          <AssignedProfileField
            assignedVersionId={assignedVersionId}
            publishedVersions={publishedVersions}
            saving={saving}
            onAssign={onAssign}
          />
          <div className="admin-panel__form-actions">
            <button
              type="button"
              className="admin-panel__action-btn"
              disabled={saving || !assignedVersionId}
              onClick={onClear}
            >
              {t(locale, "Clear workspace assignment", "Zuweisung aufheben")}
            </button>
          </div>
        </div>
      )}
    </>
  );
}
