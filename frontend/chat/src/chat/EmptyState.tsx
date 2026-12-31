import { useLocale } from "../i18n/index";
import { agentAvailabilityText, emptyStateCopy, workspaceHintText } from "./emptyStateCopy";
import type {
  ChatAgentAvailability,
  ChatToolSurface,
} from "../chatAgentTypes";

// Keep the composer as the entry point unless a constraint affects the next message.
export function EmptyState({
  projectName,
  projectId,
  agentName,
  agentAvailability = "unknown",
  toolSurface = "unknown",
}: {
  projectName: string;
  projectId?: string;
  agentName?: string;
  // Of the agent shown for the next message; "unknown" never advertises a capability.
  agentAvailability?: ChatAgentAvailability | "unknown";
  toolSurface?: ChatToolSurface;
}) {
  const locale = useLocale();
  const copy = emptyStateCopy(locale);
  const notice = agentAvailabilityText(agentAvailability, agentName ?? "", locale);
  const textOnly = !notice && toolSurface === "none";
  const message = notice || (textOnly ? copy.textOnly : workspaceHintText(projectName, projectId ?? "", locale));
  if (!message) return null;
  return (
    <div className="empty-state" role="status">
      <p>{message}</p>
      {textOnly && agentName ? <p className="empty-state__secondary">{copy.agent(agentName)}</p> : null}
    </div>
  );
}
