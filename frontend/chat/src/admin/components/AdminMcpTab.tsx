import { useEffect, useState } from "react";
import { text as t, useLocale, type Locale } from "../../i18n/index";
import { AdminHeaderActions } from "../../features/navigation/AdminHeaderSlot";
import { useActiveWorkspace } from "../../features/workspace/useActiveWorkspace";
import { AdminMcpServerList } from "./AdminMcpServerList";
import { AdminMcpServerPanel } from "./AdminMcpServerPanel";
import { AdminMcpTabModals } from "./AdminMcpTabModals";
import {
  AdminMcpWorkspaceNotice,
} from "./AdminMcpWorkspaceSelect";
import { ActionMenu } from "../../features/workflowSurfaces/ActionMenu";
import { McpAllowDrawer } from "./mcpAllow/McpAllowDrawer";
import { useMcpAllowStatus } from "./mcpAllow/useMcpAllowStatus";
import { createMcpServerActions } from "./mcpServerActions";
import type { AdminMcpTabProps, MCPServer } from "./mcpTypes";
import { mcpWorkspaceOptions } from "./mcpWorkspaceContract";

type AdminMcpTabWrapperProps = {
  ctx: Record<string, unknown>;
};

type WorkspaceOptions = ReturnType<typeof mcpWorkspaceOptions>;

const NO_SERVERS: MCPServer[] = [];

// The tab follows the shared active workspace (never the first project). A
// change clears the previous Workspace's rows so no action targets them while
// the selection effect in useAdminPanelContainerEffects reloads the tab.
function useFollowActiveWorkspace(workspaceOptions: WorkspaceOptions, ctx: AdminMcpTabProps) {
  const { mcpWorkspaceId, setMcpCatalog, setMcpServers, setMcpWorkspaceId } = ctx;
  const [activeWorkspaceId] =
    useActiveWorkspace(workspaceOptions);
  useEffect(() => {
    if (activeWorkspaceId === mcpWorkspaceId) return;
    setMcpServers([]);
    setMcpCatalog([]);
    setMcpWorkspaceId(activeWorkspaceId);
  }, [
    activeWorkspaceId,
    mcpWorkspaceId,
    setMcpCatalog,
    setMcpServers,
    setMcpWorkspaceId,
  ]);
  return activeWorkspaceId;
}

// The open server's side panel, "Allow in Workspaces" and the row actions.
function useMcpServerPanel(ctx: AdminMcpTabProps, workspaceName: string) {
  const { mcpServers, openMcpServerEdit, readJson, mcpWorkspaceId, loadMcpTab } = ctx;
  // Registered → connected → allowed → tools visible, and "Allow in Workspaces".
  const allow = useMcpAllowStatus(mcpServers);
  const [allowing, setAllowing] = useState<{ id: string; name: string } | null>(null);
  // The server whose side panel is open (by name, the registry key). It closes on its own when the server is gone.
  const [openName, setOpenName] = useState<string | null>(null);
  const openServer = mcpServers.find((server) => server.name === openName) ?? null;
  // Another Workspace may have a server of the same name; nothing opened for the previous one stays open.
  useEffect(() => {
    setOpenName(null);
    setAllowing(null);
  }, [mcpWorkspaceId]);

  const actions = createMcpServerActions({
    readJson,
    mcpWorkspaceId,
    workspaceName,
    loadMcpTab,
    setOpenName,
  });

  // Editing opens its own side panel; the server's panel steps aside (a custom server only gets the notice).
  const editServer = (server: MCPServer) => {
    if (server.catalog_slug) setOpenName(null);
    openMcpServerEdit(server);
  };

  const allowServer = (server: MCPServer) =>
    setAllowing(server.id ? { id: server.id, name: server.name } : null);

  return { allow, allowing, setAllowing, openName, setOpenName, openServer, ...actions, editServer, allowServer };
}

type ServerPanel = ReturnType<typeof useMcpServerPanel>;

// The "⋯" menu of a row and of the side panel; Remove (danger, confirmed) comes last.
function mcpServerMenu(panel: ServerPanel, server: MCPServer, locale: Locale, inPanel = false) {
  const { editServer, disconnectServer, connectServer, allowServer, removeServer } = panel;
  return (
    <ActionMenu
      row={{ objectName: server.name }}
      items={[
        ...(inPanel
          ? []
          : [
              { label: t(locale, "Edit", "Bearbeiten"), onSelect: () => editServer(server) },
              server.connected
                ? { label: t(locale, "Disconnect", "Trennen"), onSelect: () => void disconnectServer(server.name) }
                : { label: t(locale, "Connect", "Verbinden"), onSelect: () => void connectServer(server.name) },
              ...(server.id ? [{ label: t(locale, "Allow in Workspaces", "In Arbeitsbereichen erlauben"), onSelect: () => allowServer(server) }] : []),
            ]),
        ...(server.source_url
          ? [{
              label: t(locale, "Open source", "Quelle öffnen"),
              onSelect: () => window.open(server.source_url ?? "", "_blank", "noopener,noreferrer"),
            }]
          : []),
        { label: t(locale, "Remove…", "Entfernen…"), danger: true, onSelect: () => void removeServer(server.name) },
      ]}
    />
  );
}

// Both create flows (each opens a side panel); the catalog is the primary way. The Workspace is the global
// switch's (no own selector on this page).
function McpHeaderButtons({ hasWorkspace, onCustom, onCatalog }: { hasWorkspace: boolean; onCustom: () => void; onCatalog: () => void }) {
  const locale = useLocale();
  return (
      <AdminHeaderActions>
        <button
          type="button"
          className="admin-panel__action-btn"
          onClick={onCustom}
          disabled={!hasWorkspace}
          data-testid="mcp-add-custom"
        >
          {t(locale, "Add custom MCP", "Eigenen MCP-Server hinzufügen")}
        </button>
        <button
          type="button"
          className="admin-panel__action-btn admin-panel__action-btn--primary"
          onClick={onCatalog}
          disabled={!hasWorkspace}
          data-testid="mcp-install"
        >
          {t(locale, "Install from catalog", "Aus Katalog installieren")}
        </button>
      </AdminHeaderActions>
  );
}

// The open server's side panel and, on top of it, "Allow in Workspaces".
function McpServerSurfaces({ panel, workspaceId }: { panel: ServerPanel; workspaceId: string }) {
  const locale = useLocale();
  const { openServer, allowing, allow, setOpenName, setAllowing } = panel;
  return (
    <>
      {/* While "Allow in Workspaces" is open the server's panel steps aside, so Escape closes the drawer on top. */}
      {openServer && !allowing ? (
        <AdminMcpServerPanel
          server={openServer}
          workspaceId={workspaceId || undefined}
          status={openServer.id ? allow.status?.get(openServer.id) : undefined}
          onClose={() => setOpenName(null)}
          onEdit={panel.editServer}
          onConnect={(name) => void panel.connectServer(name)}
          onDisconnect={(name) => void panel.disconnectServer(name)}
          onAllow={panel.allowServer}
          menu={mcpServerMenu(panel, openServer, locale, true)}
        />
      ) : null}
      {allowing ? (
        <McpAllowDrawer serverId={allowing.id} serverName={allowing.name} onClose={() => setAllowing(null)}
          onSaved={() => { setAllowing(null); allow.reload(); }} />
      ) : null}
    </>
  );
}

// Opens and closes the preset catalog; choosing a preset closes it and opens the install form. Every opening starts
// with an empty search.
function mcpCatalogActions({ setShowMcpCatalog, setMcpCatalogSearch, openMcpCatalogInstall }: AdminMcpTabProps) {
  const openCatalog = () => {
    setMcpCatalogSearch("");
    setShowMcpCatalog(true);
  };
  const closeCatalog = () => setShowMcpCatalog(false);
  const selectCatalogPreset = (preset: AdminMcpTabProps["filteredMcpCatalog"][number]) => {
    setShowMcpCatalog(false);
    setMcpCatalogSearch("");
    openMcpCatalogInstall(preset);
  };
  return { openCatalog, closeCatalog, selectCatalogPreset };
}

export function AdminMcpTab({ ctx: rawCtx }: AdminMcpTabWrapperProps) {
  const locale = useLocale();
  const loadedCtx = rawCtx as AdminMcpTabProps;
  const { adminProjects, mcpWorkspaceId } = loadedCtx;

  const workspaceOptions = mcpWorkspaceOptions(adminProjects);
  const activeWorkspaceId = useFollowActiveWorkspace(workspaceOptions, loadedCtx);
  // Until the switch has reached the registry, the rows still belong to the previous Workspace: none is shown and
  // nothing can be created, opened or changed there.
  const switching = Boolean(activeWorkspaceId) && activeWorkspaceId !== mcpWorkspaceId;
  const mcpServers = switching ? NO_SERVERS : loadedCtx.mcpServers;
  const ctx: AdminMcpTabProps = { ...loadedCtx, mcpServers };
  const workspaceName =
    workspaceOptions.find((option) => option.id === mcpWorkspaceId)?.name ??
    mcpWorkspaceId;
  const hasWorkspace = Boolean(mcpWorkspaceId) && !switching;
  const panel = useMcpServerPanel(ctx, workspaceName);

  const { openCatalog, closeCatalog, selectCatalogPreset } = mcpCatalogActions(ctx);
  const showTable = workspaceOptions.length > 0 && Boolean(activeWorkspaceId);

  return (
    <div className="admin-mcp-page">
      <McpHeaderButtons hasWorkspace={hasWorkspace} onCustom={ctx.openCustomMcpForm} onCatalog={openCatalog} />

      <AdminMcpWorkspaceNotice options={workspaceOptions} value={activeWorkspaceId} />

      {showTable ? (
        <AdminMcpServerList
          servers={mcpServers}
          getMcpIconColor={ctx.getMcpIconColor}
          renderMcpIcon={ctx.renderMcpIcon}
          allowStatus={panel.allow.status}
          selectedName={panel.openName}
          onOpen={(server) => panel.setOpenName(server.name)}
          rowMenu={(server) => mcpServerMenu(panel, server, locale)}
          // The page header already offers "Install from catalog"; the empty line does not repeat it.
          empty={{
            text: switching
              ? t(locale, "Loading the MCP servers of this Workspace…", "MCP-Server dieses Arbeitsbereichs werden geladen …")
              : t(locale, "No MCP servers in this Workspace yet.", "Noch keine MCP-Server in diesem Arbeitsbereich."),
            testId: "mcp-empty",
          }}
        />
      ) : null}

      <McpServerSurfaces panel={panel} workspaceId={mcpWorkspaceId} />

      <AdminMcpTabModals ctx={ctx} workspaceName={workspaceName} closeCatalog={closeCatalog}
        onSelectPreset={selectCatalogPreset} />
    </div>
  );
}
