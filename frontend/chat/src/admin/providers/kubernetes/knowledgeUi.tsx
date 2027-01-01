import type { ProviderKnowledgeUi } from "../../../features/providers/knowledgeTypes";
import { Cell, KubernetesFields } from "./KnowledgeFields";

const ui: ProviderKnowledgeUi = { kind: "kubernetes", Cell, Fields: KubernetesFields };
export default ui;
