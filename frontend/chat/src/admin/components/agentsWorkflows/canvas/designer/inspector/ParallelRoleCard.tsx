// One role of a "Parallel work" box: its name, agent, model, what it may do and whether its items need a proof.
import type { DesignerCatalog, FieldIssue } from "../types";
import { Card, Problems, SelectField, TextField, ToggleField } from "./fields";
import { record, text } from "./inspectorValues";
import { CAPABILITY_ORDER, capabilityName } from "./labels";
import { ROLE_NAME } from "./nodeDefaults";
import { modelDisplayName } from "../../../../../../features/header/runDetailsFacts";

type Props = {
  role: string;
  config: unknown;
  // The name as typed; it may not be a valid role name yet.
  shownName: string;
  catalog: DesignerCatalog;
  editable: boolean;
  issues: FieldIssue[];
  open: boolean;
  onToggle: () => void;
  onRename: (typed: string) => void;
  onRemove: () => void;
  setRole: (path: string, value: unknown) => void;
};

export function ParallelRoleCard({
  role, config, shownName, catalog, editable, issues, open, onToggle, onRename, onRemove, setRole,
}: Props) {
  const template = record(config);
  const contract = record(template.workflow_contract);
  const agent = catalog.agents.find((item) => item.key === text(template.agent));
  const ceiling = agent ? CAPABILITY_ORDER.indexOf(agent.capability_ceiling) : CAPABILITY_ORDER.length - 1;
  const model = text(template.model);
  const meta = [agent?.name, model ? modelDisplayName(model) : "", capabilityName(text(contract.capability_class))]
    .filter(Boolean).join(" · ");
  return (
    <Card title={role} meta={meta} open={open} problem={issues.length > 0}
      onToggle={onToggle} removeLabel="Remove role" onRemove={editable ? onRemove : undefined}>
      <TextField label="Role name" value={shownName} disabled={!editable}
        hint={ROLE_NAME.test(shownName) ? "Lower-case, e.g. backend." : "Lower-case letters, digits, - or _; starts with a letter."}
        onChange={onRename} />
      <SelectField label="Agent" value={text(template.agent)} disabled={!editable}
        options={catalog.agents.map((item) => ({ value: item.key, label: item.name }))}
        onChange={(key) => setRole("agent", key)} />
      <TextField label="Model (optional)" value={model} disabled={!editable} placeholder="e.g. claude-haiku-5-5"
        hint={model ? `Shown as ${modelDisplayName(model)}.` : "Empty: the agent's own model."}
        onChange={(value) => setRole("model", value.trim() || undefined)} />
      <SelectField label="What it may do" value={text(contract.capability_class)} disabled={!editable}
        hint={agent ? `${agent.name} may do at most: ${capabilityName(agent.capability_ceiling)}.` : undefined}
        options={CAPABILITY_ORDER.filter((_item, index) => index <= ceiling)
          .map((item) => ({ value: item, label: capabilityName(item) }))}
        onChange={(value) => setRole("workflow_contract.capability_class", value)} />
      <ToggleField label="Its items prove their change with a test" checked={template.needs_proof !== false}
        disabled={!editable} onChange={(on) => setRole("needs_proof", on ? undefined : false)} />
      <Problems issues={issues} />
    </Card>
  );
}
