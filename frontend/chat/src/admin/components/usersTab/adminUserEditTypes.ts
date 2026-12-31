// The props of the admin user edit panel; its save handlers take their callbacks from the same contract.
import type { FormEvent } from "react";
import type {
  AdminIdentityGroupRow,
  AdminUserApiKeyRow,
  AdminUserOidcIdentityRow,
  AdminUserRow,
} from "./identityTypes";

export type AdminUserEditPanelProps = {
  user: AdminUserRow | null;
  roleNames: string[];
  groups: AdminIdentityGroupRow[];
  apiKeys: AdminUserApiKeyRow[];
  apiKeyName: string;
  apiKeyScopes: string;
  apiKeyExpiresAt: string;
  apiKeyCreatedSecret: string | null;
  apiKeyError: string | null;
  apiKeyLoading: string | null;
  oidcIdentities: AdminUserOidcIdentityRow[];
  oidcIdentityError: string | null;
  oidcIdentityLoading: boolean;
  userActionLoading: string | null;
  setApiKeyName: (v: string) => void;
  setApiKeyScopes: (v: string) => void;
  setApiKeyExpiresAt: (v: string) => void;
  onClose: () => void;
  onSaveProfile: (
    userId: string,
    payload: {
      username: string;
      email: string;
      display_name: string;
      account_type: string;
    },
  ) => Promise<void>;
  onSaveRole: (userId: string, roles: string[]) => void | Promise<void>;
  onSaveGroups: (
    user: AdminUserRow,
    groupIds: string[],
  ) => void | Promise<boolean | void>;
  actionError?: string | null;
  onResetPassword: (userId: string, password: string) => Promise<void>;
  onCreateApiKey: (event: FormEvent) => void;
  onRevokeApiKey: (key: AdminUserApiKeyRow) => void;
};
