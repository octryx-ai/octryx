import { PageHeader } from "../../layout/PageHeader";
import type { ProjectOption } from "../../chatOptionTypes";
import { PersonalEngineCard } from "../../features/engines/PersonalEngineCard";
import { useActiveWorkspace } from "../../features/workspace/useActiveWorkspace";
import { LinkedAccountsPanel } from "../../features/profile/LinkedAccountsPanel";
import { text, useLocale } from "../../i18n/index";
import { LanguageSelect } from "../../i18n/LanguageSelect";

// My settings → Profile: the signed-in user's linked external accounts (self-service), their coding engine
// (Claude Code or Codex) in the Workspace in focus, and the language of this browser.
export function ProfilePage({ projects = [], fallbackWorkspaceId = null }: {
  projects?: ProjectOption[];
  fallbackWorkspaceId?: string | null;
}) {
  const locale = useLocale();
  const [workspaceId] = useActiveWorkspace(projects, fallbackWorkspaceId);
  const workspaceName = projects.find((project) => project.id === workspaceId)?.name ?? "";
  return (
    <>
      <div className="admin-panel__header">
        <PageHeader eyebrow={text(locale, "My settings", "Meine Einstellungen")} title={text(locale, "Profile", "Profil")}
          purpose={text(locale,
            "Your accounts in other systems, so pull requests and work items count as yours, the coding engine your sessions run on, and your language.",
            "Ihre Konten in anderen Systemen, damit Pull Requests und Arbeitselemente Ihnen zugeordnet werden, die Coding-Engine Ihrer Sitzungen und Ihre Sprache.")} />
      </div>
      <div className="admin-panel__body">
        <div className="admin-panel__stack">
          <LinkedAccountsPanel userId="me" ownAccounts />
          <PersonalEngineCard projectId={workspaceId} workspaceName={workspaceName} />
          <div className="ds-card">
            <LanguageSelect />
          </div>
        </div>
      </div>
    </>
  );
}
