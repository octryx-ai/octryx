import type { Contribution } from "../../foundry/contracts";
import { FindingsView } from "./FindingsView";

// Displays a payload the run view was already authorized to load, so it asks for no capability of its own.
export const contribution: Contribution<{ value: unknown }> = {
  id: "review.findings",
  version: 1,
  slot: "run.findings",
  scope: "both",
  requires: [],
  View: FindingsView,
};
