// The agent guidance the server projects for the bootstrap and the turn response
// (backend services/session/chat_agent_guidance.py).

export type ChatAgentAvailability = "available" | "inactive" | "unavailable";
export type ChatToolSurface = "none" | "governed" | "unknown";

export type ChatAgentIdentity = {
  id: string;
  name: string | null;
  availability: ChatAgentAvailability;
};

export type ChatAgentGuidance = {
  contractVersion: 1;
  sessionId: string | null;
  nextTurnAgent: ChatAgentIdentity | null;
  nextTurnAgentSource:
    | "session_binding"
    | "launch_request"
    | "none";
  // The latest recorded turn: written when a turn is prepared, so it may have failed or still run.
  lastTurnAgent: ChatAgentIdentity | null;
  lastTurnSelectionSource: string | null;
  toolSurface: ChatToolSurface;
  contentSource:
    | "published_revision"
    | "live_draft_row"
    | "needs_publication"
    | "unknown";
};
