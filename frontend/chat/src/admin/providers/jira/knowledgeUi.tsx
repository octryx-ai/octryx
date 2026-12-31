import type { ProviderKnowledgeUi } from "../../../features/providers/knowledgeTypes";
import { Cell, Fields } from "./knowledgeFields";
import { KnowledgeJiraReleasesDrawer } from "../../components/workspaceKnowledge/KnowledgeJiraReleasesDrawer";

const ui: ProviderKnowledgeUi = { kind: "jira", Fields, Cell, Drawer: KnowledgeJiraReleasesDrawer };
export default ui;
