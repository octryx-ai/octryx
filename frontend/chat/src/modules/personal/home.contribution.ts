import type { Contribution } from "../../foundry/contracts";
import type { HomePayload } from "../../features/extensions/workspaceHomeContext";
import { PersonalHome } from "./PersonalHome";

export const contribution: Contribution<HomePayload> = {
  id: "personal.focus", version: 1, slot: "workspace.home", scope: "workspace", requires: [], View: PersonalHome,
};
