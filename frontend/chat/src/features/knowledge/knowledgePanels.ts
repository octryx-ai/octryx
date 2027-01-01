import { createContext, useContext, type ComponentType } from "react";

// The panels the Knowledge pages show but do not own: Admin implements them and hands them in where it opens
// the pages (admin/components/workspaceKnowledge/AdminKnowledgeArea.tsx).

export type KnowledgeSearchPanelProps = { workspaceId: string; isAdmin?: boolean };

export type EntityGraphViewsProps = {
  projectId: string;
  setProjectId: (value: string) => void;
  projects: { id: string; name: string }[];
  // Knowledge → Explore drives the graph from its shared filter bar: the term, one entity type and the entity
  // selected in the other view.
  query?: string;
  onlyType?: string;
  selectName?: string;
  onSelectedName?: (name: string) => void;
  onTypes?: (nodeTypes: Record<string, number> | undefined) => void;
  onSearchFor?: (name: string) => void;
  onShowList?: () => void;
};

export type KnowledgePanels = {
  SearchPanel: ComponentType<KnowledgeSearchPanelProps>;
  EntityGraphViews: ComponentType<EntityGraphViewsProps>;
};

export const KnowledgePanelsContext = createContext<KnowledgePanels | null>(null);

export function useKnowledgePanels(): KnowledgePanels {
  const panels = useContext(KnowledgePanelsContext);
  if (!panels) throw new Error("The Knowledge pages need their panels: open them through modules/knowledge/KnowledgeArea.");
  return panels;
}
