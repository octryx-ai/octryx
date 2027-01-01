import type { WorkIntakeRules } from "../intakeTypes";

const list = (value: string[] | boolean | string | null | undefined) => (Array.isArray(value) ? value : []);

export const intake: WorkIntakeRules = {
  label: "ServiceNow",
  initial: () => ({ tables: ["incident"], excluded_states: [] }),
  name: (what) => `ServiceNow ${list(what.tables).join(", ") || "incident"}`,
  check: (what) => list(what.tables).length ? null : "Pick at least one table.",
  discover: (what, found) => list(what.excluded_states).length ? what : { ...what, excluded_states: found.excluded_states ?? [] },
  describe(what, t) {
    const parts: string[] = [];
    parts.push(list(what.tables).join(", ") || "incident");
    if (list(what.excluded_states).length) parts.push(`${t("excluding", "ohne")} ${list(what.excluded_states).join(", ")}`);
    return parts;
  },
};
