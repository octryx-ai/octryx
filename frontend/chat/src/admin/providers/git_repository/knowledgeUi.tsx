import type { ProviderKnowledgeUi } from "../../../features/providers/knowledgeTypes";
import { Cell } from "./KnowledgeCell";
import { KnowledgeGitRepositoryFields } from "../../components/workspaceKnowledge/KnowledgeGitRepositoryFields";

const ui: ProviderKnowledgeUi = { kind: "git_repository", Cell, Fields: KnowledgeGitRepositoryFields };
export default ui;
