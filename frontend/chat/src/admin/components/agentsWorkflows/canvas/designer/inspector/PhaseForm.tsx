// Inspector form for an agent step: agent, capability, checks, steps, results, tools, file rules and limits.
import { ChipInput, NumberField, SelectField, Technical, TextField } from "./fields";
import { ChecksEditor, StepsEditor } from "./InspectorListEditors";
import { ToolsEditor } from "./InspectorToolsEditor";
import { objects, record, strings, text, toolChoices, type Config, type FormProps } from "./inspectorValues";
import { CAPABILITY_ORDER, capabilityName, exitName, paramName } from "./labels";
import { issuesAt } from "./patch";
import { PhaseFileRules } from "./PhaseFileRules";

type SectionProps = Pick<FormProps, "editable" | "issues" | "set">;

function PhaseResults({ config, editable, issues, set }: SectionProps & { config: Config }) {
  return (
    <section className="dsi-group" aria-label="Possible results">
      <h4 className="dsi-group__title">Possible results</h4>
      <ChipInput label="The agent ends with one of" values={strings(config.result_values)} disabled={!editable}
        placeholder="e.g. Fix needed" addLabel="Add result" format={exitName}
        hint="Optional. A condition after this step can branch on these results."
        issues={issuesAt(issues, "config.result_values")}
        onChange={(values) => set("result_values", values.length
          ? values.map((value) => value.trim().toLowerCase().replace(/\s+/g, "_")) : undefined)} />
    </section>
  );
}

function PhaseTechnical({ config, contract, editable, issues, set }: SectionProps & { config: Config; contract: Config }) {
  return (
    <Technical open={issuesAt(issues, "config.workflow_contract.workflow_id").length > 0
      || issuesAt(issues, "config.workflow_contract.workflow_class").length > 0}>
      <TextField label="Technical name" value={text(contract.workflow_id) || text(config.workflow_id)} disabled={!editable}
        issues={issuesAt(issues, "config.workflow_contract.workflow_id")}
        onChange={(value) => set("workflow_contract.workflow_id", value)} />
      <TextField label="Technical kind" value={text(contract.workflow_class) || text(config.workflow_class)}
        disabled={!editable} issues={issuesAt(issues, "config.workflow_contract.workflow_class")}
        onChange={(value) => set("workflow_contract.workflow_class", value)} />
    </Technical>
  );
}

function PhaseLimits({ limits, editable, set }: Pick<SectionProps, "editable" | "set"> & { limits: Config }) {
  if (!Object.keys(limits).length) return null;
  return (
    <section className="dsi-group" aria-label="Limits">
      <h4 className="dsi-group__title">Limits</h4>
      {Object.entries(limits).map(([key, value]) => (
        <NumberField key={key} label={paramName(key)} min={1} disabled={!editable}
          value={typeof value === "number" ? value : null}
          onChange={(next) => set(`workflow_contract.limits.${key}`, next ?? undefined)} />
      ))}
    </section>
  );
}

export function PhaseForm({ node, catalog, editable, issues, set, setAll }: FormProps) {
  const config = node.config ?? {};
  const contract = record(config.workflow_contract);
  const agent = catalog.agents.find((item) => item.key === text(config.agent));
  const ceiling = agent ? CAPABILITY_ORDER.indexOf(agent.capability_ceiling) : CAPABILITY_ORDER.length - 1;
  const allowlist = strings(record(config.tool_policy).allowlist);
  return (
    <>
      <SelectField label="Agent" value={text(config.agent)} disabled={!editable} issues={issuesAt(issues, "config.agent")}
        options={catalog.agents.map((item) => ({ value: item.key, label: item.name }))}
        onChange={(key) => set("agent", key)} />
      <SelectField label="What it may do" value={text(contract.capability_class)} disabled={!editable}
        issues={issuesAt(issues, "config.workflow_contract.capability_class")}
        hint={agent ? `${agent.name} may do at most: ${capabilityName(agent.capability_ceiling)}.` : undefined}
        options={CAPABILITY_ORDER.filter((_item, index) => index <= ceiling)
          .map((item) => ({ value: item, label: capabilityName(item) }))}
        onChange={(value) => set("workflow_contract.capability_class", value)} />
      <ChecksEditor checks={objects(contract.checks)} types={catalog.checkTypes} tools={toolChoices(catalog)}
        base="config.workflow_contract.checks"
        title="Done when" empty="Nothing checked yet. Add a check (or a required step below), so the run knows when this step is done."
        editable={editable} issues={issuesAt(issues, "config.workflow_contract.checks")}
        set={(checks) => set("workflow_contract.checks", checks)} />
      <StepsEditor contract={contract} catalog={catalog} editable={editable}
        issues={issuesAt(issues, "config.workflow_contract.source_steps")}
        set={(steps) => set("workflow_contract.source_steps", steps)} />
      <PhaseResults config={config} editable={editable} issues={issues} set={set} />
      <ToolsEditor allowlist={allowlist} catalog={catalog} editable={editable} hasRules={contract.path_rules !== undefined}
        issues={issuesAt(issues, "config.tool_policy.allowlist")} set={(values) => set("tool_policy.allowlist", values)} />
      <PhaseFileRules pathRules={contract.path_rules} allowlist={allowlist} editable={editable} issues={issues}
        set={set} setAll={setAll} />
      <PhaseTechnical config={config} contract={contract} editable={editable} issues={issues} set={set} />
      <PhaseLimits limits={record(contract.limits)} editable={editable} set={set} />
    </>
  );
}
