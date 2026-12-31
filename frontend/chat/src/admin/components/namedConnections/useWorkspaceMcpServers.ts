// The data behind a Workspace's MCP servers: which ones it allows, and the servers it can use.
import { useEffect, useState } from "react";
import { MCP_ALLOW_API, allowErrorText } from "../mcpAllow/mcpAllowContract";
import { mcpServersListPath } from "../mcpWorkspaceContract";
import { parseMcpServerRows } from "./mcpServerListingModel";
import type { McpServerRow } from "./mcpServerListingModel";

export type ReadJson = <T = unknown>(url: string, init?: RequestInit) => Promise<T>;

export function useMcpServerAllowance(projectId: string, readJson: ReadJson) {
  const [allowed, setAllowed] = useState<Record<string, boolean>>({});
  const [error, setError] = useState("");
  const allowUrl = `${MCP_ALLOW_API}/workspaces/${encodeURIComponent(projectId)}/mcp-servers`;

  useEffect(() => {
    readJson<{ servers?: { server_id?: string; allowed?: boolean }[] }>(allowUrl)
      .then((body) => setAllowed(Object.fromEntries((body.servers ?? []).map((row) => [String(row.server_id), row.allowed === true]))))
      .catch(() => setAllowed({}));
  }, [allowUrl, readJson]);

  const toggle = async (serverId: string, next: boolean) => {
    setError("");
    try {
      await readJson(`${allowUrl}/${encodeURIComponent(serverId)}`, { method: "PUT", body: JSON.stringify({ allowed: next }) });
      setAllowed((current) => ({ ...current, [serverId]: next }));
    } catch (failure) {
      setError(allowErrorText(failure));
    }
  };

  return { allowed, error, toggle };
}

/** The listed servers; null while they load and when the listing failed. */
export function useMcpServerRows(projectId: string, readJson: ReadJson) {
  const [rows, setRows] = useState<McpServerRow[] | null>(null);

  useEffect(() => {
    let live = true;
    setRows(null);
    readJson(mcpServersListPath(projectId))
      .then((raw) => {
        if (live) setRows(parseMcpServerRows(raw, projectId));
      })
      .catch(() => {
        if (live) setRows(null);
      });
    return () => {
      live = false;
    };
  }, [projectId, readJson]);

  return rows;
}
