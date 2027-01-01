import { useState } from "react";
import {
  createDefaultDatabaseConnectorForm,
  createDefaultDatabaseToolForm,
  createDefaultGithubConnectorRepoForm,
} from "../config/adminPanelDefaults";
import type { AdminConnectorHealthLog, GitHubConnectorRepository } from "../../features/governance/adminPanelTypes.usersProviders";

type DatabaseConnectorDraft = {
  description: string;
  db_type: string;
  host: string;
  port: string;
  database: string;
  username: string;
  password: string;
  dsn: string;
  driver: string;
  file_path: string;
  is_active: boolean;
};

type DatabaseConnectorTestResult = { ok: boolean; summary: string; details?: string };

// The repositories of the GitHub connector and the form that creates one.
function useGithubConnectorRepoState() {
  const [githubConnectorRepositories, setGithubConnectorRepositories] =
    useState<GitHubConnectorRepository[]>([]);
  const [
    githubConnectorRepositoriesLoading,
    setGithubConnectorRepositoriesLoading,
  ] = useState(false);
  const [
    githubConnectorRepoCreateLoading,
    setGithubConnectorRepoCreateLoading,
  ] = useState(false);
  const [githubConnectorRepoError, setGithubConnectorRepoError] = useState<
    string | null
  >(null);
  const [githubConnectorRepoForm, setGithubConnectorRepoForm] = useState(() =>
    createDefaultGithubConnectorRepoForm(),
  );

  return {
    githubConnectorRepoCreateLoading,
    setGithubConnectorRepoCreateLoading,
    githubConnectorRepoError,
    setGithubConnectorRepoError,
    githubConnectorRepoForm,
    setGithubConnectorRepoForm,
    githubConnectorRepositories,
    setGithubConnectorRepositories,
    githubConnectorRepositoriesLoading,
    setGithubConnectorRepositoriesLoading,
  };
}

// The "add database connector" and "add database tool" forms with their saving and error state.
function useDatabaseFormState() {
  const [databaseConnectorForm, setDatabaseConnectorForm] = useState(() =>
    createDefaultDatabaseConnectorForm(),
  );
  const [databaseToolForm, setDatabaseToolForm] = useState(() =>
    createDefaultDatabaseToolForm(),
  );
  const [databaseConnectorSaving, setDatabaseConnectorSaving] = useState(false);
  const [databaseToolSaving, setDatabaseToolSaving] = useState(false);
  const [databaseConnectorError, setDatabaseConnectorError] = useState<
    string | null
  >(null);
  const [databaseToolError, setDatabaseToolError] = useState<string | null>(
    null,
  );

  return {
    databaseConnectorError,
    setDatabaseConnectorError,
    databaseConnectorForm,
    setDatabaseConnectorForm,
    databaseConnectorSaving,
    setDatabaseConnectorSaving,
    databaseToolError,
    setDatabaseToolError,
    databaseToolForm,
    setDatabaseToolForm,
    databaseToolSaving,
    setDatabaseToolSaving,
  };
}

// The database connector list: connection tests, which forms and rows are open, and the row drafts.
function useDatabaseConnectorListState() {
  const [databaseConnectorTestBusy, setDatabaseConnectorTestBusy] = useState<
    string | null
  >(null);
  const [databaseConnectorTestResult, setDatabaseConnectorTestResult] =
    useState<Record<string, DatabaseConnectorTestResult>>({});
  const [showAddDatabaseConnector, setShowAddDatabaseConnector] =
    useState(false);
  const [showAddDatabaseTool, setShowAddDatabaseTool] = useState(false);
  const [expandedDatabaseConnector, setExpandedDatabaseConnector] = useState<
    string | null
  >(null);
  const [databaseConnectorDrafts, setDatabaseConnectorDrafts] = useState<
    Record<string, DatabaseConnectorDraft>
  >({});

  return {
    databaseConnectorDrafts,
    setDatabaseConnectorDrafts,
    databaseConnectorTestBusy,
    setDatabaseConnectorTestBusy,
    databaseConnectorTestResult,
    setDatabaseConnectorTestResult,
    expandedDatabaseConnector,
    setExpandedDatabaseConnector,
    showAddDatabaseConnector,
    setShowAddDatabaseConnector,
    showAddDatabaseTool,
    setShowAddDatabaseTool,
  };
}

function useConnectorHealthState() {
  const [connectorHealthHistory, setConnectorHealthHistory] = useState<
    Record<string, AdminConnectorHealthLog[]>
  >({});
  const [connectorHealthLoading, setConnectorHealthLoading] = useState<
    string | null
  >(null);

  return {
    connectorHealthHistory,
    setConnectorHealthHistory,
    connectorHealthLoading,
    setConnectorHealthLoading,
  };
}

export function useAdminConnectorFormState() {
  const githubRepoState = useGithubConnectorRepoState();
  const databaseFormState = useDatabaseFormState();
  const databaseConnectorListState = useDatabaseConnectorListState();
  const healthState = useConnectorHealthState();

  return {
    ...githubRepoState,
    ...databaseFormState,
    ...databaseConnectorListState,
    ...healthState,
  };
}
