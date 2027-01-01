import type { ComponentProps } from "react";
import { KnowledgeAreaPage } from "../../chat/knowledge/index";
import { KnowledgePanelsContext, type KnowledgePanels } from "../../features/knowledge/knowledgePanels";

type Props = ComponentProps<typeof KnowledgeAreaPage> & { panels: KnowledgePanels };

// The Knowledge pages with the search and graph panels of the host that opens them.
export function KnowledgeArea({ panels, ...page }: Props) {
  return (
    <KnowledgePanelsContext.Provider value={panels}>
      <KnowledgeAreaPage {...page} />
    </KnowledgePanelsContext.Provider>
  );
}
