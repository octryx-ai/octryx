import { useKnowledgePanels, type EntityGraphViewsProps } from "./knowledgePanels";

// The entity graph of Knowledge → Explore as the host of the Knowledge pages provides it.
export function AdminEntityGraphViews(props: EntityGraphViewsProps) {
  const { EntityGraphViews } = useKnowledgePanels();
  return <EntityGraphViews {...props} />;
}
