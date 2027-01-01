import type { Contribution } from "../../foundry/contracts";
import type { HomePayload } from "../../features/extensions/workspaceHomeContext";
import { RecentWork } from "./RecentWork";

export const contribution: Contribution<HomePayload> = {
  id: "work.recent", version: 1, slot: "workspace.home", scope: "workspace", requires: ["work.read"], View: RecentWork,
};
