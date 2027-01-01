// Admin research policies tab: research profile table, create panel, profile editor panel and Workspace assignment.
import { useMemo, type FormEvent } from "react";
import { useAdminResearchPolicies } from "../hooks/useAdminResearchPolicies";
import { ResearchProfileCreatePanel, ResearchProfileEditPanel } from "./AdminResearchProfilePanels";
import { ResearchWorkspaceAssignment } from "./researchPolicies/ResearchWorkspaceAssignment";
import { researchProfileSummary } from "./researchPolicies/researchProfileSummary";
import { parsePolicySpecDraft } from "./researchPolicies/researchPolicySpecHelpers";
import type { ProjectOption } from "../../chatOptionTypes";
import { LoadingState } from "../../layout/LoadingState";
import { DataTable, type DataTableColumn } from "../../layout/DataTable";
import { StatusLabel, statusTone } from "../../layout/StatusLabel";
import { AdminHeaderActions } from "../../features/navigation/AdminHeaderSlot";
import { text as t, useLocale, type Locale } from "../../i18n/index";
import type { ResearchPolicyProfile } from "../types/researchPolicyTypes";
import "./researchPolicies/research-profiles.css";

type AdminResearchPoliciesTabProps = {
  projects: ProjectOption[];
};

const GERMAN_LIFECYCLE: Record<string, string> = {
  active: "Aktiv", archived: "Archiviert", draft: "Entwurf", published: "Veröffentlicht", inactive: "Inaktiv", unknown: "Unbekannt",
};

// A profile's lifecycle in words ("active" → "Active").
function lifecycleWords(status: string): string {
  const words = String(status || "").replace(/_/g, " ").trim();
  return words ? words.charAt(0).toUpperCase() + words.slice(1) : "Unknown";
}

type ResearchPoliciesState = ReturnType<typeof useAdminResearchPolicies>;

// The research profile columns: name, what the published version allows, version count and lifecycle. On a phone each
// profile reads as a card, so a cell carries its column name for the label beside the value.
function profileColumns(locale: Locale): DataTableColumn<ResearchPolicyProfile>[] {
  const allows = t(locale, "Allows", "Erlaubt");
  const versions = t(locale, "Versions", "Versionen");
  return [
    // The name on one line; the profile key is no column of its own (it is the tooltip and the
    // panel's subtitle).
    { key: "name", header: "Name", nowrap: true, render: (profile) => <strong title={profile.key}>{profile.name}</strong> },
    {
      key: "allows",
      header: allows,
      grow: true,
      render: (profile) => {
        const published =
          profile.versions.find((version) => version.id === profile.latest_published_version_id) || profile.versions[0];
        return (
          <div className="research-profiles__cell" data-label={allows}>
            <span className="admin-panel__cell--muted">{researchProfileSummary(published?.spec, locale)}</span>
          </div>
        );
      },
    },
    {
      key: "versions",
      header: versions,
      width: "6rem",
      align: "end",
      render: (profile) => <div className="research-profiles__cell" data-label={versions}><span>{profile.versions.length}</span></div>,
    },
    {
      key: "status",
      header: "Status",
      width: "8rem",
      nowrap: true,
      render: (profile) => {
        const words = lifecycleWords(profile.lifecycle_status);
        return (
          <div className="research-profiles__cell" data-label="Status">
            <StatusLabel label={t(locale, words, GERMAN_LIFECYCLE[words.toLowerCase()] ?? words)} tone={statusTone(words)} />
          </div>
        );
      },
    },
  ];
}

function ResearchProfilesTable({ state, onOpen }: { state: ResearchPoliciesState; onOpen: (profile: ResearchPolicyProfile) => void }) {
  const locale = useLocale();
  return (
    <div className="research-profiles">
      <DataTable<ResearchPolicyProfile>
        label={t(locale, "Research profiles", "Rechercheprofile")}
        testId="research-profiles-table"
        rows={state.payload.profiles}
        rowKey={(profile) => profile.id}
        onOpen={onOpen}
        selectedKey={state.editingProfileId || null}
        empty={{
          text: t(locale, "No research profiles yet.", "Noch keine Rechercheprofile."),
          action: { label: t(locale, "New profile", "Neues Profil"), onClick: () => state.setShowCreateProfile(true) },
        }}
        columns={profileColumns(locale)}
      />
    </div>
  );
}

// Refresh and the create flow's entry, in the admin page header.
function ResearchHeaderActions({ state }: { state: ResearchPoliciesState }) {
  const locale = useLocale();
  return (
    <AdminHeaderActions>
      <button
        type="button"
        className="admin-panel__action-btn"
        onClick={() => void state.loadPolicies()}
        disabled={state.saving}
      >
        {t(locale, "Refresh", "Aktualisieren")}
      </button>
      <button
        type="button"
        className="admin-panel__action-btn admin-panel__action-btn--primary"
        onClick={() => state.setShowCreateProfile(true)}
        data-testid="research-profile-new"
      >
        {t(locale, "New profile", "Neues Profil")}
      </button>
    </AdminHeaderActions>
  );
}

// Creating a profile closes its panel once created; a row opens the profile at its published (or first) version.
function researchProfileHandlers(state: ResearchPoliciesState) {
  const handleCreateProfile = (e?: FormEvent) => {
    e?.preventDefault();
    void state.createProfile().then((created) => { if (created) state.setShowCreateProfile(false); });
  };
  const openProfile = (profile: ResearchPolicyProfile) => {
    state.setSelectedProfileId(profile.id);
    state.setEditingProfileId(profile.id);
    state.setSelectedVersionId(profile.latest_published_version_id || profile.versions[0]?.id || "");
  };
  const closeEditor = () => state.setEditingProfileId("");
  return { handleCreateProfile, openProfile, closeEditor };
}

export function AdminResearchPoliciesTab({
  projects,
}: AdminResearchPoliciesTabProps) {
  const state = useAdminResearchPolicies(projects);

  const selectedSpec = useMemo(() => {
    try {
      return parsePolicySpecDraft(state.specDraft);
    } catch {
      return state.selectedVersion?.spec || {};
    }
  }, [state.selectedVersion?.spec, state.specDraft]);

  const { handleCreateProfile, openProfile, closeEditor } = researchProfileHandlers(state);

  if (state.loading) {
    return (
      <LoadingState label="research profiles" variant="cards" rows={3} />
    );
  }

  return (
    <div className="admin-users">
      <ResearchHeaderActions state={state} />

      {state.error ? (
        <div className="admin-panel__error">{state.error}</div>
      ) : null}
      {state.notice ? (
        <div className="admin-panel__success">{state.notice}</div>
      ) : null}

      {state.showCreateProfile ? (
        <ResearchProfileCreatePanel state={state} onCreate={handleCreateProfile} />
      ) : null}

      {/* A row opens the profile in the side panel, where it is edited (no Edit buttons in rows). */}
      <ResearchProfilesTable state={state} onOpen={openProfile} />

      {/* ── Edit panel ── */}
      {state.editingProfileId && state.selectedProfile ? (
        <ResearchProfileEditPanel state={state} profile={state.selectedProfile} selectedSpec={selectedSpec} onClose={closeEditor} />
      ) : null}

      <ResearchWorkspaceAssignment
        projects={projects}
        selectedProjectId={state.selectedProjectId}
        workspacePolicy={state.workspacePolicy}
        publishedVersions={state.publishedVersions}
        saving={state.saving}
        onAssign={(versionId) => void state.assignWorkspacePolicy(versionId)}
        onClear={() => void state.clearWorkspacePolicy()}
      />
    </div>
  );
}
