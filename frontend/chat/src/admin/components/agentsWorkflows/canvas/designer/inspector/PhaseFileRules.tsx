// The "Writing files" section of an agent step: whether file rules apply, where it may write and create files.
import { ChipInput, Problems, ToggleField } from "./fields";
import { record, strings, type FormProps } from "./inspectorValues";
import { SHELL_TOOLS } from "./nodeIssues";
import { issuesAt, setIn } from "./patch";

type Props = Pick<FormProps, "editable" | "issues" | "set" | "setAll"> & {
  // The step's path rules as configured; undefined when no rules are set.
  pathRules: unknown;
  allowlist: string[];
};

export function PhaseFileRules({ pathRules, allowlist, editable, issues, set, setAll }: Props) {
  const rules = record(pathRules);
  const hasRules = pathRules !== undefined;
  const setRules = (key: string, value: unknown) => {
    const next = setIn(rules, key, value);
    set("workflow_contract.path_rules", Object.keys(next).length ? next : undefined);
  };
  return (
    <section className="dsi-group" aria-label="Writing files">
      <h4 className="dsi-group__title">Writing files</h4>
      <ToggleField label="Set rules for writing files" checked={hasRules} disabled={!editable}
        hint={hasRules ? undefined : "Off: the step may write wherever its tools allow."}
        onChange={(on) => {
          setAll([
            ["workflow_contract.path_rules", on ? { protect_confirmed_tests: true } : undefined],
            ...(on ? [["tool_policy.allowlist", allowlist.filter((tool) => !SHELL_TOOLS.includes(tool))] as [string, unknown]] : []),
          ]);
        }} />
      <Problems issues={issues.filter((issue) => issue.path === "config.workflow_contract.path_rules")} />
      {hasRules ? (
        <>
          <ChipInput label="May only change files in" values={strings(rules.write)} disabled={!editable}
            placeholder="e.g. src/**" addLabel="Add folder"
            hint="Optional. ** means any folder below. None: no folder limit."
            issues={issuesAt(issues, "config.workflow_contract.path_rules.write")}
            onChange={(values) => setRules("write", values.length ? values : undefined)} />
          <ToggleField label="Protect the confirmed tests" checked={rules.protect_confirmed_tests === true}
            disabled={!editable}
            hint="The tests a person confirmed stay as they are. The step changes only existing files and creates new ones only where allowed below."
            onChange={(on) => setRules("protect_confirmed_tests", on ? true : undefined)} />
          <ChipInput label="May create new files in" values={strings(rules.create)}
            disabled={!editable || rules.protect_confirmed_tests !== true} placeholder="e.g. tests/**" addLabel="Add folder"
            hint={rules.protect_confirmed_tests === true ? "Optional." : "Only when the confirmed tests are protected."}
            issues={issuesAt(issues, "config.workflow_contract.path_rules.create")}
            onChange={(values) => setRules("create", values.length ? values : undefined)} />
        </>
      ) : null}
    </section>
  );
}
