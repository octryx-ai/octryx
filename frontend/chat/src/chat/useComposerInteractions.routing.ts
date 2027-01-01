// Composer routing handlers: @-mention agent pick, agent group and agent selection.
import type {
  ComposerInteractionHandlers,
  UseComposerInteractionsArgs,
} from "./useComposerInteractions.types";

// Takes the "@query" out of the text and routes the message to the picked agent.
function createAtAgentHandler({
  composerValue,
  setComposerValue,
  atMention,
  setAtMention,
  textareaRef,
  agentOptions,
  setSelectedAgentId,
  setSelectedAgentGroupId,
  setRoutingOverridesEnabled,
}: UseComposerInteractionsArgs): ComposerInteractionHandlers["handleSelectAtAgent"] {
  return (agent) => {
    const before = composerValue.slice(0, atMention.startPos);
    const after = composerValue.slice(
      atMention.startPos + 1 + atMention.query.length,
    );
    setComposerValue(`${before}${after}`.trimStart());
    setRoutingOverridesEnabled(true);
    setSelectedAgentId(agent.id);
    const matchingAgent = agentOptions.find((item) => item.id === agent.id);
    setSelectedAgentGroupId(matchingAgent?.groupId || "");
    setAtMention({ open: false, query: "", startPos: -1 });
    textareaRef.current?.focus();
  };
}

export function createComposerRoutingHandlers(args: UseComposerInteractionsArgs): Pick<
  ComposerInteractionHandlers,
  "handleSelectAtAgent" | "handleAgentGroupChange" | "handleAgentSelection"
> {
  const {
    agentOptions,
    selectedAgentId,
    setSelectedAgentId,
    setSelectedAgentGroupId,
    setRoutingOverridesEnabled,
  } = args;

  const handleAgentGroupChange = (nextGroupId: string) => {
    setRoutingOverridesEnabled(true);
    setSelectedAgentGroupId(nextGroupId);
    if (!selectedAgentId) {
      return;
    }
    const nextAgent = agentOptions.find(
      (agent) => agent.id === selectedAgentId,
    );
    if (!nextGroupId || nextAgent?.groupId === nextGroupId) {
      return;
    }
    setSelectedAgentId("");
  };

  const handleAgentSelection = (nextAgentId: string) => {
    setRoutingOverridesEnabled(Boolean(nextAgentId));
    setSelectedAgentId(nextAgentId);
    const nextAgent = agentOptions.find((agent) => agent.id === nextAgentId);
    if (nextAgent?.groupId) {
      setSelectedAgentGroupId(nextAgent.groupId);
    }
  };

  return {
    handleSelectAtAgent: createAtAgentHandler(args),
    handleAgentGroupChange,
    handleAgentSelection,
  };
}
