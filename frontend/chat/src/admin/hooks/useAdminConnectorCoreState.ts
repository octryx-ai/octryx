import { useState } from "react";
import type { AdminAgentMode } from "../types/adminPanelTypes.agents";
import type { AdminConnector, AdminDatabaseConnector, AdminDatabaseTool, AdminToolCatalogEntry } from "../../features/governance/adminPanelTypes.usersProviders";

// What the server lists: connectors, database connectors and tools, the tool catalog and the agent modes.
function useConnectorCatalogState() {
  const [connectors, setConnectors] = useState<AdminConnector[]>([]);
  const [databaseConnectors, setDatabaseConnectors] = useState<
    AdminDatabaseConnector[]
  >([]);
  const [databaseTools, setDatabaseTools] = useState<AdminDatabaseTool[]>([]);
  const [toolCatalog, setToolCatalog] = useState<AdminToolCatalogEntry[]>([]);
  const [agentModes, setAgentModes] = useState<AdminAgentMode[]>([]);

  return {
    agentModes,
    setAgentModes,
    connectors,
    setConnectors,
    databaseConnectors,
    setDatabaseConnectors,
    databaseTools,
    setDatabaseTools,
    toolCatalog,
    setToolCatalog,
  };
}

// The connector page's own state: search, the open connector, unsaved drafts, and running saves and tests.
function useConnectorEditingState() {
  const [showAddConnector, setShowAddConnector] = useState(false);
  const [connectorCatalogSearch, setConnectorCatalogSearch] = useState("");
  const [expandedConnector, setExpandedConnector] = useState<string | null>(
    null,
  );
  const [connectorDraft, setConnectorDraft] = useState<
    Record<string, Record<string, string>>
  >({});
  const [connectorPolicyDraft, setConnectorPolicyDraft] = useState<
    Record<
      string,
      {
        tool_instructions: string;
        extra_tools: string[];
        disabled_tools: string[];
      }
    >
  >({});
  const [connectorToolSearch, setConnectorToolSearch] = useState<
    Record<string, string>
  >({});
  const [connectorSaving, setConnectorSaving] = useState<string | null>(null);
  const [connectorTesting, setConnectorTesting] = useState<string | null>(null);
  const [connectorTestResult, setConnectorTestResult] = useState<
    Record<string, { ok: boolean; summary: string; details?: string }>
  >({});

  return {
    connectorCatalogSearch,
    setConnectorCatalogSearch,
    connectorDraft,
    setConnectorDraft,
    connectorPolicyDraft,
    setConnectorPolicyDraft,
    connectorSaving,
    setConnectorSaving,
    connectorTesting,
    setConnectorTesting,
    connectorTestResult,
    setConnectorTestResult,
    connectorToolSearch,
    setConnectorToolSearch,
    expandedConnector,
    setExpandedConnector,
    showAddConnector,
    setShowAddConnector,
  };
}

export function useAdminConnectorCoreState() {
  const catalog = useConnectorCatalogState();
  const editing = useConnectorEditingState();
  return { ...catalog, ...editing };
}
