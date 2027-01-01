import type { ProviderChat } from "../chatTypes";
import { ConfluenceDeltaInline, ConfluenceSyncInline } from "./chatCards";

const chat: ProviderChat = {
  key: "confluence",
  inlineTools: {
    list_confluence_page_updates: ConfluenceDeltaInline,
    sync_confluence_knowledge_map: ConfluenceSyncInline,
  },
};

export default chat;
