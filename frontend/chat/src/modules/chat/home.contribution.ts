import type { Contribution } from "../../foundry/contracts";
import type { HomePayload } from "../../features/extensions/workspaceHomeContext";
import { RecentConversations } from "./RecentConversations";

export const contribution: Contribution<HomePayload> = {
  id: "chat.recent", version: 1, slot: "workspace.home", scope: "workspace", requires: [], View: RecentConversations,
};
