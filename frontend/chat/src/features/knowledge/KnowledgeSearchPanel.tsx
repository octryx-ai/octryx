import { useKnowledgePanels, type KnowledgeSearchPanelProps } from "./knowledgePanels";

// Knowledge → Search as the host of the Knowledge pages provides it.
export function KnowledgeSearchPanel(props: KnowledgeSearchPanelProps) {
  const { SearchPanel } = useKnowledgePanels();
  return <SearchPanel {...props} />;
}
