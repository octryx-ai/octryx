// The editable draft of one identity provider, shared by its requests and the hook that holds the drafts.
import type { MappingRow } from "./identityMappingRows";

export type IdentityProviderMappingDraft = {
  name: string;
  providerType: string;
  issuerUrl: string;
  discoveryUrl: string;
  clientId: string;
  scopes: string;
  claimMappings: Record<string, string>;
  groupRoleMappings: MappingRow[];
  groupGroupMappings: MappingRow[];
  defaultRoles: Set<string>;
  defaultGroupIds: Set<string>;
  autoProvisionUsers: boolean;
  isActive: boolean;
};
