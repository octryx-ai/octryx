import { text as t, useLocale } from "../../i18n/index";
import { useAdminNavigation } from "../../features/navigation/adminNavigation";
import { ChooseWorkspaceLine } from "../../features/workspace/ChooseWorkspaceLine";
import type { McpWorkspaceOption } from "./mcpWorkspaceContract";
import { EmptyLine } from "../../layout/EmptyLine";

type AdminMcpWorkspaceNoticeProps = {
  options: McpWorkspaceOption[];
  value: string;
};

export function AdminMcpWorkspaceNotice({ options, value }: AdminMcpWorkspaceNoticeProps) {
  const locale = useLocale();
  const { openAdminTab } = useAdminNavigation();

  if (options.length === 0) {
    return (
      <EmptyLine
        text={t(locale, "No active Workspace yet.", "Noch kein aktiver Arbeitsbereich.")}
        action={{ label: t(locale, "Open Workspaces", "Arbeitsbereiche öffnen"), onClick: () => openAdminTab("projects") }}
        testId="mcp-no-workspace"
      />
    );
  }
  if (!value) {
    return <ChooseWorkspaceLine projects={options} locale={locale} purpose={t(locale, "to see its MCP servers", "um dessen MCP-Server zu sehen")} testId="mcp-select-workspace" />;
  }
  return null;
}
