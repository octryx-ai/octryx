import type { IntakeDiscovery, IntakeDraft, PreviewFacts } from "../../features/work/intake/workIntakeDraft";
import type { Locale } from "../../i18n/index";
import type { WorknotePreview } from "../work/incident/incidentAnalysisModel";
import type { ComponentType } from "react";
import type { ProjectOption } from "../../chatOptionTypes";
import type { WorkItem } from "../work/workItemTypes";
import type { AnalysisSettings } from "../work/incident/incidentSettingsModel";
import type { WorkWorkflowDefinition } from "../../features/work/workSyncWorkflowTypes";

export type WorkSourceProps = {
  item: WorkItem;
  projects: ProjectOption[];
  acceptanceCriteria: string;
  part: "request" | "fields";
};

export type WorkAutomationProps = {
  settings: AnalysisSettings;
  say: (english: string, german: string) => string;
  update: (patch: Partial<AnalysisSettings>) => void;
  notWithSeat: string;
};

export type Worknote = WorknotePreview | { available: false; reason: (locale: Locale) => string };

export type WorknoteProvider = {
  preview: (itemId: string, at: string | null) => Promise<unknown>;
  send: (itemId: string, at: string | null) => Promise<unknown>;
  Section: ComponentType<{
    item: WorkItem; worknote: Worknote | null; busy: boolean; hasAnalysis: boolean; confirming: boolean;
    setConfirming: (value: boolean) => void; onSend: () => void; locale: Locale;
  }>;
};

export type IntakeWhatProps = {
  what: IntakeDraft["what"]; found: IntakeDiscovery | null; count: number | null;
  set: (patch: IntakeDraft["what"]) => void;
};
export type IntakeHowProps = {
  how: IntakeDraft["how"]; found: IntakeDiscovery | null;
  setHow: (patch: Partial<IntakeDraft["how"]>) => void;
};
export type IntakePreviewProps = { facts: PreviewFacts; summary: Record<string, unknown> };

export type ProviderWork = {
  intake?: {
    What: ComponentType<IntakeWhatProps>;
    Labels?: ComponentType<IntakeHowProps>;
    Fields?: ComponentType<IntakeHowProps>;
    analysisSettings?: boolean;
    Preview: ComponentType<IntakePreviewProps>;
  };
  worknote?: WorknoteProvider;
  reporter?: {
    ask: (workItemId: string, analysisId: string) => Promise<unknown>;
    Confirmation: ComponentType<{ count: number; busy: boolean; onSend: () => void; onCancel: () => void }>;
  };
  key: string;
  Source: ComponentType<WorkSourceProps>;
  Automation: ComponentType<WorkAutomationProps>;
  Writeback?: ComponentType<{
    workflows: WorkWorkflowDefinition[];
    workspaceId: string;
    projects: ProjectOption[];
    onChanged: () => Promise<void>;
  }>;
};
