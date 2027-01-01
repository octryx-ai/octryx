// Composer key handling: slash commands, history navigation with the arrow keys, Escape and Enter to send.
import type { KeyboardEvent } from "react";

import type {
  ComposerInteractionHandlers,
  SlashCommandOption,
  UseComposerInteractionsArgs,
} from "./useComposerInteractions.types";

type ComposerKeyEvent = KeyboardEvent<HTMLTextAreaElement>;

export const SLASH_COMMANDS: SlashCommandOption[] = [
  {
    name: "generate-task-from-chat",
    description: "Generate a task definition from this conversation",
  },
  {
    name: "generate-workflow",
    description: "Generate a draft workflow from this conversation",
  },
];

function isOlderHistoryKey(
  event: ComposerKeyEvent,
  { atMention, slashCommand, composerHistory }: UseComposerInteractionsArgs,
): boolean {
  return (
    event.key === "ArrowUp" &&
    !event.shiftKey &&
    !atMention.open &&
    !slashCommand.open &&
    composerHistory.length > 0 &&
    event.currentTarget.selectionStart === 0 &&
    event.currentTarget.selectionEnd === 0
  );
}

function isNewerHistoryKey(
  event: ComposerKeyEvent,
  { atMention, slashCommand, composerHistoryIndex }: UseComposerInteractionsArgs,
): boolean {
  return (
    event.key === "ArrowDown" &&
    !event.shiftKey &&
    composerHistoryIndex >= 0 &&
    !atMention.open &&
    !slashCommand.open &&
    event.currentTarget.selectionStart === event.currentTarget.value.length &&
    event.currentTarget.selectionEnd === event.currentTarget.value.length
  );
}

function showOlderHistory({
  composerValue,
  setComposerValue,
  composerHistory,
  composerHistoryIndex,
  setComposerHistoryIndex,
  composerNavigationDraftRef,
}: UseComposerInteractionsArgs): void {
  if (composerHistoryIndex === -1) {
    composerNavigationDraftRef.current = composerValue;
    setComposerHistoryIndex(0);
    setComposerValue(composerHistory[0] || "");
    return;
  }
  const nextIndex = Math.min(
    composerHistoryIndex + 1,
    composerHistory.length - 1,
  );
  setComposerHistoryIndex(nextIndex);
  setComposerValue(composerHistory[nextIndex] || "");
}

function showNewerHistory({
  setComposerValue,
  composerHistory,
  composerHistoryIndex,
  setComposerHistoryIndex,
  composerNavigationDraftRef,
}: UseComposerInteractionsArgs): void {
  if (composerHistoryIndex === 0) {
    setComposerHistoryIndex(-1);
    setComposerValue(composerNavigationDraftRef.current);
    composerNavigationDraftRef.current = "";
    return;
  }
  const nextIndex = composerHistoryIndex - 1;
  setComposerHistoryIndex(nextIndex);
  setComposerValue(composerHistory[nextIndex] || "");
}

function sendComposerInput({
  slashCommand,
  setSlashCommand,
  setComposerValue,
  handleSend,
}: UseComposerInteractionsArgs): void {
  if (slashCommand.open) {
    const match = SLASH_COMMANDS.find((command) =>
      command.name.startsWith(slashCommand.query),
    );
    if (match) {
      setComposerValue("");
      setSlashCommand({ open: false, query: "" });
      void handleSend(`/${match.name}`);
      return;
    }
  }
  void handleSend();
}

export function createComposerKeyDownHandler(
  args: UseComposerInteractionsArgs,
): ComposerInteractionHandlers["handleComposerKeyDown"] {
  const { atMention, setAtMention, slashCommand, setSlashCommand } = args;

  const handleComposerKeyDown = (event: ComposerKeyEvent) => {
    if (event.key === "Escape" && (atMention.open || slashCommand.open)) {
      event.preventDefault();
      setAtMention({ open: false, query: "", startPos: -1 });
      setSlashCommand({ open: false, query: "" });
      return;
    }
    if (isOlderHistoryKey(event, args)) {
      event.preventDefault();
      showOlderHistory(args);
      return;
    }
    if (isNewerHistoryKey(event, args)) {
      event.preventDefault();
      showNewerHistory(args);
      return;
    }
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      sendComposerInput(args);
    }
  };

  return handleComposerKeyDown;
}
