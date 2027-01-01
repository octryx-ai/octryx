import type { ComponentType } from "react";
import type { ToolEvent } from "../../chatThreadTypes";

export type InlineToolProps = {
  event: ToolEvent;
  result: Record<string, unknown>;
};

export type ProviderChat = {
  key: string;
  inlineTools: Record<string, ComponentType<InlineToolProps>>;
};
