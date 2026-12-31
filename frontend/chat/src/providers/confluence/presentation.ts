import type { Presentation } from "../presentationTypes";

export const presentation: Presentation = {
  connectionErrors: {
    confluence_cloud_url_without_wiki: "The Confluence Cloud address must end in /wiki.",
    confluence_sync_never_ran: "The sync has never run.",
    confluence_sync_not_configured: "The sync is not set up.",
  },
  syncReasonsDe: {
    page_tree_space_invalid: "der Bereichsschlüssel eines Seitenbaums ist kein gültiger Confluence-Bereichsschlüssel",
    page_trees_confluence_only: "Seitenbäume gibt es nur für Confluence-Quellen",
  },
  documentation: {
    no_confluence_connection: "no Confluence connection serves this space",
    space_not_allowed: "the Confluence connection does not allow this space",
  },
  families: {
    confluence: { label: "Confluence", slot: 4, icon: "M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5Q17 3 12 6v14" },
  },
  scopeKinds: {
    confluence_space: { group: "confluence", label: "Confluence space", german: "Confluence-Bereich" },
    confluence_page: { group: "confluence", label: "Confluence page", german: "Confluence-Seite" },
  },
  help: { "knowledge/workspaceKnowledge": "### Confluence\n- **Confluence space key**: it is in the page address. On Confluence Cloud `https://your-site.atlassian.net/wiki/spaces/KEY/pages/…`, on Server or Data Center `…/display/KEY/…` or `…/spaces/KEY/…`. Paste an address and the form names its key.\n- **Confluence page trees**: a tree's space must be one of the connection's allowed spaces. A page moved out of a tree is removed from this Workspace's knowledge when the next sync completes its listing." },
  catalog: ["Confluence Cloud or Server/Data Center: base URL, authentication and explicit space/page allowlists.", "Confluence Cloud, Server oder Data Center anbinden und den Zugriff auf Bereiche und Seiten begrenzen."],
};
