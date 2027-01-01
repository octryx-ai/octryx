import type { ComponentType } from "react";
import type { WorkspaceArea } from "../features/workspace/workspaceAreas";
import {
  AgentsIcon, ChatIcon, CodingIcon, DevicesIcon, HelpIcon, KnowledgeIcon, ObservabilityIcon, SettingsIcon, WorkflowIcon,
  WorkIcon,
} from "./AreaRailIcons";

export const AREA_ICONS: Record<WorkspaceArea, ComponentType> = {
  chat: ChatIcon, knowledge: KnowledgeIcon, work: WorkIcon, coding: CodingIcon, agents: AgentsIcon,
  workflows: WorkflowIcon, admin: SettingsIcon, operations: ObservabilityIcon, personal: DevicesIcon, help: HelpIcon,
};
