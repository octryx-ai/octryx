import type { ComponentType } from "react";
import type { FormState } from "../workspaceKnowledge/connectorFormTypes";
import type { ConnectorConfig, ConnectorKind, SourceConnector } from "../workspaceKnowledge/connectorTypes";

export type Scope = SourceConnector["scope"];
export type ScopeResult = { scope: Partial<ConnectorConfig> } | { problem: string };
export type ScopeProps = { lockedUrl?: boolean; urlProblem?: string | null; form: FormState; set: (patch: Partial<FormState>) => void };
export type ProviderKnowledge = {
  kind: ConnectorKind;
  label: string;
  hint: string;
  nouns: [string, string];
  nounsDe: [string, string];
  sourceName?: string;
  reasons?: Record<string, string>;
  releaseSync?: { en: string; de: string };
  spaceKey?: (value: string) => string | null;
  refusal?: (reason: string, field: unknown, message: string) => string | null;
  position?: number;
  pinnable?: boolean;
  initial: (scope: Scope, connector: SourceConnector) => Partial<FormState>;
  stored: (scope: Scope, connector: SourceConnector) => Partial<ConnectorConfig>;
  validate: (form: FormState) => ScopeResult;
  summary: (scope: Scope, german: boolean) => string;
};

export type ProviderKnowledgeUi = {
  kind: ConnectorKind;
  Fields?: ComponentType<ScopeProps>;
  Cell: ComponentType<{ connector: SourceConnector }>;
  Drawer?: ComponentType<{ workspaceId: string; connectorKey: string; onClose: () => void; onSaved: () => void }>;
};

export function splitKeys(raw: string, transform: (key: string) => string): string[] {
  return Array.from(new Set(raw.split(/[\s,]+/).map((item) => transform(item.trim())).filter(Boolean)));
}
