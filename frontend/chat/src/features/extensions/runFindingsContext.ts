import { createContext } from "react";
import type { SlotRegistry } from "../../foundry/registry";

export type Payload = { value: unknown };
export const RunFindingsContext = createContext<SlotRegistry<Payload> | null>(null);
