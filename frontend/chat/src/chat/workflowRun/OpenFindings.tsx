import { RunFindingsSlot } from "../../features/extensions/RunFindingsSlot";

// Without a known workspace the slot gets null (global scope); undefined would resolve to no view at all.
export function OpenFindings({ value, workspaceId = null }: { value: unknown; workspaceId?: string | null }) {
  return <RunFindingsSlot value={value} workspaceId={workspaceId} surface="desktop" />;
}
