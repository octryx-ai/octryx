export type Presentation = {
  reporterErrors?: Record<string, string>;
  reporterErrorsDe?: Record<string, string>;
  oauthHints?: Record<string, string>;
  oauthHintsDe?: Record<string, string>;
  help?: Record<string, string>;
  catalog?: [string, string];
  connectionErrors?: Record<string, string>;
  triggerLabels?: Record<string, string>;
  syncReasonsDe?: Record<string, string>;
  flowLabels?: Record<string, string>;
  documentation?: Record<string, string>;
  taskNames?: Record<string, [string, string]>;
  actions?: Record<string, [string, string]>;
  events?: Record<string, [string, string]>;
  families?: Record<string, { label: string; slot: number; icon: string }>;
  sourceSettings?: Record<string, { field: string; label: string; labelDe: string; placeholder: string }>;
  scopeKinds?: Record<string, { group: string; label: string; german: string }>;
};
