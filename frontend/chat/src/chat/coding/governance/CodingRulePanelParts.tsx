// The two bodies of the rule panel: the facts of a rule that is changed elsewhere, and the form of a Workspace rule.
import { OptionCards } from "../../../features/settingsKit/SettingsKit";
import {
  FILE_TOOLS, RULE_KINDS, type RuleDraft, type RuleKind, type ToolRule,
} from "../../../features/workspaceSettings/workspaceSettingsModel";
import { text, useLocale, type Locale } from "../../../i18n/index";
import { FormSection } from "../../../layout/FormSection";
import { EDIT_PLACES, builtInOnly } from "./codingRuleDraft";
import { rulesText, sourceName } from "./codingRulesGerman";
import { ruleText, type CodingRuleRow, type RuleEditPlace } from "./codingRulesTable";

const SOURCE_WORDS: Record<string, string> = {
  "Built-in": "Built in: applies to every Workspace",
  Workspace: "This Workspace's command & file rules",
  "Not in a policy yet": "A protected-path rule that is not in a policy yet",
};

const sourceText = (row: CodingRuleRow, locale: Locale) => row.sources
  .map((source) => (SOURCE_WORDS[source] ? rulesText(locale, SOURCE_WORDS[source]) : sourceName(locale, source))).join(" · ");

export function CodingRuleFacts({ row, onOpenEditPlace }: {
  row: CodingRuleRow;
  onOpenEditPlace: (place: RuleEditPlace) => void;
}) {
  const locale = useLocale();
  return (
    <dl className="coding-rule-panel__facts" data-testid="coding-rule-facts">
      <dt>{rulesText(locale, "Rule")}</dt><dd>{ruleText(row.rule)}</dd>
      {row.pattern ? (
        <><dt>{rulesText(locale, "Pattern")}</dt><dd><code className="coding-rules__code">{row.pattern}</code></dd></>
      ) : null}
      <dt>{rulesText(locale, "Applies to")}</dt><dd>{row.appliesTo}</dd>
      <dt>{rulesText(locale, "Source")}</dt><dd>{sourceText(row, locale)}</dd>
      {builtInOnly(row) ? null : (
        <>
          <dt>{rulesText(locale, "Changed in")}</dt>
          <dd>
            <button type="button" className="work-link" data-testid="coding-rule-edit-place"
              onClick={() => onOpenEditPlace(row.edit)}>{rulesText(locale, EDIT_PLACES[row.edit])}</button>
          </dd>
        </>
      )}
    </dl>
  );
}

type DraftFieldsProps = {
  draft: RuleDraft;
  // The stored rule being changed; null when adding one.
  rule: ToolRule | null;
  update: (patch: Partial<RuleDraft>) => void;
};

function RuleDraftFields({ draft, rule, update }: DraftFieldsProps) {
  const locale = useLocale();
  const fileTools = (rule?.kind === "path_denied" && rule.tools?.length ? rule.tools : FILE_TOOLS).join(", ");
  return draft.kind === "path_denied" ? (
    <>
      <label className="admin-panel__field">
        <span>{rulesText(locale, "Path pattern (glob)")}</span>
        <input className="admin-panel__input" value={draft.glob} data-testid="coding-rule-glob" placeholder="**/.env"
          onChange={(event) => update({ glob: event.target.value })} />
      </label>
      <p className="coding-rule-panel__hint">
        {text(locale, `Applies to the file tools ${fileTools}.`, `Gilt für die Datei-Tools ${fileTools}.`)}</p>
    </>
  ) : (
    <>
      <label className="admin-panel__field">
        <span>{rulesText(locale, draft.kind === "command_prefix_denied" ? "Command (the words it starts with)" : "Command")}</span>
        <input className="admin-panel__input" value={draft.command} data-testid="coding-rule-command"
          onChange={(event) => update({ command: event.target.value })} />
      </label>
      {draft.kind !== "command_prefix_denied" ? (
        <label className="admin-panel__field">
          <span>{rulesText(locale, "Argument")}</span>
          <input className="admin-panel__input" value={draft.argument} data-testid="coding-rule-argument"
            onChange={(event) => update({ argument: event.target.value })} />
        </label>
      ) : null}
    </>
  );
}

export function CodingRuleForm({ row, draft, rule, update, shownProblems }: DraftFieldsProps & {
  row: CodingRuleRow | null;
  // Empty until the person tried to save.
  shownProblems: string[];
}) {
  const locale = useLocale();
  return (
    <>
      <FormSection title={rulesText(locale, "Kind of rule")}>
        <OptionCards<RuleKind> name="coding-rule-kind" label={rulesText(locale, "Kind of rule")} value={draft.kind}
          onChange={(kind) => update({ kind })}
          options={RULE_KINDS.map((item) => ({ value: item.kind, title: rulesText(locale, item.label), desc: rulesText(locale, item.desc) }))} />
      </FormSection>
      <FormSection title={rulesText(locale, "Rule")}>
        <RuleDraftFields draft={draft} rule={rule} update={update} />
        {shownProblems.length ? (
          <ul className="coding-rule-panel__problems" role="alert" data-testid="coding-rule-problems">
            {shownProblems.map((line) => <li key={line}>{rulesText(locale, line)}</li>)}
          </ul>
        ) : null}
      </FormSection>
      {row ? (
        <p className="coding-rule-panel__source">{`${rulesText(locale, "Source")}: ${sourceText(row, locale)}`}</p>
      ) : null}
    </>
  );
}
