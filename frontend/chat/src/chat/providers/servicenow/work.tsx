import { ServiceNowWhat, SkippedPreview } from "./Intake";
import { WorknoteSection } from "./WorknoteSection";
import { previewWorknote, sendWorknote } from "./worknote";
import type { ProviderWork } from "../workTypes";
import { WorkItemServiceNowSource } from "./WorkItemServiceNowSource";

import { ServiceNowAutomation } from "./ServiceNowAutomation";

const work: ProviderWork = {
  intake: { What: ServiceNowWhat, analysisSettings: true, Preview: SkippedPreview },
  key: "servicenow", Source: WorkItemServiceNowSource, Automation: ServiceNowAutomation,
  worknote: { preview: previewWorknote, send: sendWorknote, Section: WorknoteSection },
};

export default work;
