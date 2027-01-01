import { useContext } from "react";
import type { ViewContext } from "../../foundry/contracts";
import { SlotOutlet } from "../../foundry/registry";

import { RunFindingsContext, type Payload } from "./runFindingsContext";

// The payload already passed server access checks. The viewer cannot fetch data or grant a decision.
export function RunFindingsSlot({ value, workspaceId, surface }: Payload & {
  workspaceId: string | null;
  surface: ViewContext["surface"];
}) {
  const registry = useContext(RunFindingsContext);
  if (!registry) return null;
  return <SlotOutlet registry={registry} context={{ workspaceId, surface, capabilities: [] }} value={{ value }} />;
}
