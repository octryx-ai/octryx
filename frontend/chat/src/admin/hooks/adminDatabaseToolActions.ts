// Database tool actions: create, open the create form for a connector, and delete SQL tools.
import type { AdminDatabaseTool } from "../../features/governance/adminPanelTypes.usersProviders";
import type { UseAdminConnectorManagementArgs } from "./useAdminConnectorManagement.types";

type DatabaseToolActionArgs = Pick<
  UseAdminConnectorManagementArgs,
  | "readJson"
  | "databaseToolForm"
  | "setDatabaseToolForm"
  | "setDatabaseToolSaving"
  | "setDatabaseToolError"
  | "setShowAddDatabaseTool"
  | "setDatabaseTools"
>;

type DatabaseToolForm = DatabaseToolActionArgs["databaseToolForm"];

/** Throws when the parameters schema is not valid JSON. */
function databaseToolRequestBody(form: DatabaseToolForm) {
  return {
    connector_id: form.connector_id,
    tool_name: form.tool_name.trim(),
    display_name: form.display_name.trim(),
    description: form.description.trim(),
    sql_template: form.sql_template,
    parameters_schema: JSON.parse(form.parameters_schema || "{}"),
    row_level_security_rules: form.row_level_security_rules
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean),
    allowed_roles: form.allowed_roles
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean),
    max_rows: Number(form.max_rows || "100"),
    timeout_seconds: Number(form.timeout_seconds || "30"),
    is_active: form.is_active,
  };
}

/** The form after a create: the tool's own fields are reset, the connector and limits stay. */
function clearedDatabaseToolForm(form: DatabaseToolForm): DatabaseToolForm {
  return {
    ...form,
    tool_name: "database_tool_",
    display_name: "",
    description: "",
    sql_template: "select 1 as example",
    parameters_schema:
      '{\n  "type": "object",\n  "properties": {},\n  "required": []\n}',
  };
}

function withDatabaseTool(tools: AdminDatabaseTool[], created: AdminDatabaseTool) {
  return [...tools, created].sort((a, b) =>
    a.tool_name.localeCompare(b.tool_name),
  );
}

export function createDatabaseToolActions({
  readJson,
  databaseToolForm,
  setDatabaseToolForm,
  setDatabaseToolSaving,
  setDatabaseToolError,
  setShowAddDatabaseTool,
  setDatabaseTools,
}: DatabaseToolActionArgs) {
  const handleCreateDatabaseTool = async () => {
    setDatabaseToolSaving(true);
    setDatabaseToolError(null);
    try {
      const body = databaseToolRequestBody(databaseToolForm);
      const created = await readJson<AdminDatabaseTool>(
        "/admin/chat/api/panel/database-tools",
        {
          method: "POST",
          body: JSON.stringify(body),
        },
      );
      setDatabaseTools((prev) => withDatabaseTool(prev, created));
      setDatabaseToolForm(clearedDatabaseToolForm);
      setShowAddDatabaseTool(false);
    } catch (err) {
      setDatabaseToolError(
        err instanceof Error ? err.message : "Failed to create database tool",
      );
    } finally {
      setDatabaseToolSaving(false);
    }
  };

  const openCreateDatabaseTool = (connectorId: string) => {
    setDatabaseToolError(null);
    setDatabaseToolForm((prev) => ({
      ...prev,
      connector_id: connectorId || prev.connector_id,
    }));
    setShowAddDatabaseTool(true);
  };

  const handleDeleteDatabaseTool = async (toolId: string, toolName: string) => {
    if (!confirm(`Delete database tool "${toolName}"?`)) return;
    try {
      await readJson(`/admin/chat/api/panel/database-tools/${toolId}`, {
        method: "DELETE",
      });
      setDatabaseTools((prev) => prev.filter((item) => item.id !== toolId));
    } catch (err) {
      setDatabaseToolError(
        err instanceof Error ? err.message : "Failed to delete database tool",
      );
    }
  };

  return { handleCreateDatabaseTool, handleDeleteDatabaseTool, openCreateDatabaseTool };
}
