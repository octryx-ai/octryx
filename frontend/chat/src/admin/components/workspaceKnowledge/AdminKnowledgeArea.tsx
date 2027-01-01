import type { ComponentProps } from "react";
import { KnowledgeSearchPanel } from "./KnowledgeSearchPanel";
import { AdminEntityGraphViews } from "../entityGraph/AdminEntityGraphViews";
import { KnowledgeArea } from "../../../modules/knowledge/KnowledgeArea";
import type { KnowledgePanels } from "../../../features/knowledge/knowledgePanels";

const PANELS: KnowledgePanels = { SearchPanel: KnowledgeSearchPanel, EntityGraphViews: AdminEntityGraphViews };

// The Knowledge pages inside the admin shell, with the search and the entity graph Admin owns.
export function AdminKnowledgeArea(props: Omit<ComponentProps<typeof KnowledgeArea>, "panels">) {
  return <KnowledgeArea {...props} panels={PANELS} />;
}
