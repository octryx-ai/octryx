import { readJson } from "../../features/format/adminPanelHelpers";
import { PersonalFocus } from "../../features/personal/PersonalFocus";
import type { ViewContext } from "../../foundry/contracts";

export function PersonalHome({ context }: { context: ViewContext }) {
  return context.workspaceId
    ? <PersonalFocus key={context.workspaceId} workspace={context.workspaceId} request={readJson} />
    : null;
}
