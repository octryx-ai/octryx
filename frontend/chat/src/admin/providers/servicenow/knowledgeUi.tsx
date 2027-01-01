import type { ProviderKnowledgeUi } from "../../../features/providers/knowledgeTypes";
import { Cell, Fields } from "./knowledgeFields";

const ui: ProviderKnowledgeUi = { kind: "servicenow", Fields, Cell };
export default ui;
