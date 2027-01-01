import { useMemo } from "react";

import { connectorCardShown } from "../components/connectorsTab/configuredConnectorStatus";
import type { AdminToolCatalogEntry, AdminConnector } from "../../features/governance/adminPanelTypes.usersProviders";
import type { AdminChannelRow as AdminChannel } from "../components/channelTypes";
import type { MCPCatalogEntry } from "../components/mcpTypes";

type UseAdminCatalogFiltersArgs = {
  connectors: AdminConnector[];
  expandedConnector: string | null;
  connectorCatalogSearch: string;
  availableChannels: AdminChannel[];
  channelCatalogSearch: string;
  mcpCatalog: MCPCatalogEntry[];
  mcpCatalogSearch: string;
  toolCatalog: AdminToolCatalogEntry[];
};

/** The items whose searchable text contains the search, ignoring case and surrounding spaces. */
function filterBySearch<T>(items: T[], search: string, searchText: (item: T) => string): T[] {
  const query = search.trim().toLowerCase();
  return items.filter((item) => searchText(item).toLowerCase().includes(query));
}

const connectorText = (connector: AdminConnector) =>
  `${connector.label} ${connector.description} ${connector.tool_name}`;

const channelText = (channel: AdminChannel) =>
  `${channel.name} ${channel.description} ${channel.plugin_id}`;

const mcpText = (preset: MCPCatalogEntry) =>
  `${preset.name} ${preset.vendor || ""} ${preset.description} ${preset.transport}`;

const toolText = (tool: AdminToolCatalogEntry) =>
  `${tool.name} ${tool.description} ${tool.default_connector || ""} ${(tool.connectors || []).join(" ")}`;

export function useAdminCatalogFilters({
  connectors,
  expandedConnector,
  connectorCatalogSearch,
  availableChannels,
  channelCatalogSearch,
  mcpCatalog,
  mcpCatalogSearch,
  toolCatalog,
}: UseAdminCatalogFiltersArgs) {
  const configuredConnectors = useMemo(
    () => connectors.filter((connector) => connector.configured),
    [connectors],
  );

  const availableConnectors = useMemo(
    () => connectors.filter((connector) => !connector.configured),
    [connectors],
  );

  const visibleConnectors = useMemo(
    () =>
      connectors.filter((connector) => connectorCardShown(connector, expandedConnector)),
    [connectors, expandedConnector],
  );

  const filteredAvailableConnectors = useMemo(
    () => filterBySearch(availableConnectors, connectorCatalogSearch, connectorText),
    [availableConnectors, connectorCatalogSearch],
  );

  const filteredAvailableChannels = useMemo(
    () => filterBySearch(availableChannels, channelCatalogSearch, channelText),
    [availableChannels, channelCatalogSearch],
  );

  const filteredMcpCatalog = useMemo(
    () => filterBySearch(mcpCatalog, mcpCatalogSearch, mcpText),
    [mcpCatalog, mcpCatalogSearch],
  );

  const filteredToolCatalog = useMemo(
    () => filterBySearch(toolCatalog, connectorCatalogSearch, toolText),
    [connectorCatalogSearch, toolCatalog],
  );

  return {
    availableConnectors,
    configuredConnectors,
    filteredAvailableChannels,
    filteredAvailableConnectors,
    filteredMcpCatalog,
    filteredToolCatalog,
    visibleConnectors,
  };
}
