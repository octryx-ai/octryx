// What a provider pack brings to the admin pages. `model.ts` of a pack is pure (no components), `ui.tsx` has its forms.
import type { ComponentType } from "react";
import type { Locale } from "../../i18n/index";
import type { AdminConnector } from "../../features/governance/adminPanelTypes.usersProviders";
import type { ConnectorDraft, ProjectConnectorAccess } from "../components/projectsTab/ProjectConnectorSettingsHelpers";
import type { UseAdminConnectorManagementArgs } from "../hooks/useAdminConnectorManagement.types";

type Draft = Record<string, string>;
type ReadJson = <T = unknown>(url: string, init?: RequestInit) => Promise<T>;

export type SignInView = { errors: Record<string, unknown>; mode?: unknown };
export type TestEndpoint = { endpoint: string; label: string; ok: boolean; text: string };
export type RepositoryActions = {
  handleLoadGithubConnectorRepositories: () => Promise<void>;
  handleCreateGithubConnectorRepository: () => Promise<void>;
};

export type ProviderModel = {
  connectionLink?: { href: string; label: (locale: Locale) => string };
  key: string;
  /** The guided setup of the global connector. */
  setup?: {
    view: (connector: AdminConnector, draft: Draft) => any;
    hasErrors: (view: any) => boolean;
    testNote: (locale: Locale) => string;
  };
  /** The fields this pack writes on save; "all" leaves none to the generic handling. */
  save?: {
    fields: (connector: AdminConnector, draft: Draft) => Record<string, unknown>;
    owned: () => readonly string[] | "all";
  };
  /** The sign-in form of named and Workspace connections, by the server descriptor's form kind. */
  signIn?: {
    form: string;
    view: (connector: AdminConnector, draft: Draft) => SignInView;
    saveFields: (connector: AdminConnector, draft: Draft) => Record<string, unknown>;
    secretOf?: (view: SignInView) => { field: string; label: string } | null;
  };
  /** A Workspace may have its own connection of this provider. */
  workspaceConnection?: boolean;
  testEndpoints?: (testResult: any) => TestEndpoint[];
  repositoryActions?: (args: UseAdminConnectorManagementArgs) => RepositoryActions;
};

export type SetupFieldsProps = {
  connector: any; draft: any; view: any; ctx: Record<string, unknown>; rebind: any; showAllErrors: boolean;
};
export type SignInFieldsProps = {
  toolName: string; connector: AdminConnector; draft: Draft; view: any;
  set: (field: string, value: string) => void; showAllErrors: boolean;
};
export type LimitFieldsProps = {
  connector: ProjectConnectorAccess; projectId: string; readJson: ReadJson; draft: ConnectorDraft;
  update: (patch: Partial<ConnectorDraft>) => void;
};

export type ProviderUi = {
  DocumentationTarget?: ComponentType<{ projectId: string; isAdmin: boolean }>;
  key: string;
  SetupFields?: ComponentType<SetupFieldsProps>;
  SignInFields?: ComponentType<SignInFieldsProps>;
  limitKeys?: readonly string[];
  LimitFields?: ComponentType<LimitFieldsProps>;
  ConnectorPanel?: ComponentType<{ connector: any; ctx: Record<string, unknown> }>;
};
