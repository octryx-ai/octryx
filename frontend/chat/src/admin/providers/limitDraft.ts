export type ProjectConnectorAccess = {
  connector_name: string;
  label: string;
  description: string;
  limit_fields: string[];
  global_configured: boolean;
  global_active: boolean;
  project_enabled: boolean;
  project_limits: Record<string, unknown>;
  inherited_limits: Record<string, unknown>;
  effective_limits: Record<string, unknown>;
  inherits_global_limits: boolean;
};

export type ConnectorDraft = {
  enabled: boolean;
  genericLimits: Record<string, string>;
  storedLimits: Record<string, unknown>;
  [field: string]: unknown;
};
