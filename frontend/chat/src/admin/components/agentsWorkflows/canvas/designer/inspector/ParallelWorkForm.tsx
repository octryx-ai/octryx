// The side panel of a "Parallel work" box (teamwork WP-D, mock board 12): which agent step writes the work plan, the
// roles the plan may use (each runs as its own agent step: agent, model, what it may do) and whether independent
// items run at the same time. How many items and which roles a run really uses is the coordinator's plan.
import { useState } from "react";

import type { DefNode, DesignerCatalog, FieldIssue } from "../types";
import { Problems, SelectField, ToggleField } from "./fields";
import { record, text } from "./inspectorValues";
import { nextRoleName, renameRole, roleTemplate } from "./nodeDefaults";
import { ParallelRoleCard } from "./ParallelRoleCard";
import { issuesAt } from "./patch";

type Props = {
  node: DefNode;
  nodes: DefNode[];
  catalog: DesignerCatalog;
  editable: boolean;
  issues: FieldIssue[];
  set: (path: string, value: unknown) => void;
};

const concernsRole = (issue: FieldIssue, role: string) =>
  issue.message.includes(`'${role}'`) || issue.path.startsWith(`config.roles.${role}`);

export function ParallelWorkForm({ node, nodes, catalog, editable, issues, set }: Props) {
  const config = node.config ?? {};
  const roles = record(config.roles);
  const names = Object.keys(roles);
  const [open, setOpen] = useState<Set<string>>(() => new Set());
  const [draftName, setDraftName] = useState<Record<string, string>>({});
  const toggle = (role: string) => setOpen((current) => {
    const next = new Set(current);
    if (next.has(role)) next.delete(role);
    else next.add(role);
    return next;
  });
  const rename = (role: string, typed: string) => {
    const next = typed.trim().toLowerCase();
    setDraftName((current) => ({ ...current, [role]: typed }));
    const renamed = renameRole(roles, role, next);
    if (renamed !== roles) {
      set("roles", renamed);
      setDraftName(({ [role]: _gone, ...rest }) => rest);
      setOpen((current) => new Set([...current].map((key) => (key === role ? next : key))));
    }
  };
  const remove = (role: string) => set("roles", Object.fromEntries(Object.entries(roles).filter(([key]) => key !== role)));
  const addRole = () => {
    const name = nextRoleName(roles);
    set(`roles.${name}`, roleTemplate());
    setOpen((current) => new Set(current).add(name));
  };
  const planners = nodes.filter((item) => item.type === "phase" && item.id !== node.id);
  const roleIssues = issuesAt(issues, "config.roles");
  return (
    <>
      <SelectField label="Plan comes from" value={text(config.plan)} disabled={!editable} empty="Choose…"
        issues={issuesAt(issues, "config.plan")}
        hint="The agent step before this box that writes the work plan. “replan” leads back to it."
        options={planners.map((item) => ({ value: item.id, label: item.label || item.id }))}
        onChange={(plan) => set("plan", plan || undefined)} />
      <section className="dsi-group" aria-label="Roles the plan may use">
        <h4 className="dsi-group__title">Roles the plan may use</h4>
        <span className="admin-panel__hint">Each item of the plan runs as one of these roles, in its own session.</span>
        {!names.length ? <span className="admin-panel__hint">No role yet. Add at least one.</span> : null}
        {names.map((role) => (
          <ParallelRoleCard key={role} role={role} config={roles[role]} shownName={draftName[role] ?? role} catalog={catalog}
            editable={editable} issues={roleIssues.filter((issue) => concernsRole(issue, role))} open={open.has(role)}
            onToggle={() => toggle(role)} onRename={(typed) => rename(role, typed)} onRemove={() => remove(role)}
            setRole={(path, value) => set(`roles.${role}.${path}`, value)} />
        ))}
        {editable ? (
          <button type="button" className="admin-panel__action-btn" data-testid="parallel-add-role" onClick={addRole}>
            + Add role
          </button>
        ) : null}
        <Problems issues={roleIssues.filter((issue) => !names.some((role) => concernsRole(issue, role)))} />
      </section>
      <ToggleField label="Items without dependencies run at the same time" checked={config.parallel !== false}
        disabled={!editable} hint={config.parallel === false ? "Off: one item after the other, each in its own session." : undefined}
        onChange={(on) => set("parallel", on ? undefined : false)} />
    </>
  );
}
