import { useState, type ReactNode } from "react";

import { ActionMenu } from "../../../features/workflowSurfaces/ActionMenu";
import { ruleDraftProblems, type RuleDraft, type ToolRule } from "../../../features/workspaceSettings/workspaceSettingsModel";
import { useLocale } from "../../../i18n/index";
import { SidePanel } from "../../../layout/SidePanel";
import { draftOf, savedRule } from "./codingRuleDraft";
import { rulesText } from "./codingRulesGerman";
import { CodingRuleFacts, CodingRuleForm } from "./CodingRulePanelParts";
import { ruleText, type CodingRuleRow, type RuleEditPlace } from "./codingRulesTable";

// Coding › Rules: a row opens its rule in the side panel. A Workspace command & file rule can be
// changed there and removed (⋯), saved the way "Add rule" saves it (the Workspace's coding settings); a built-in rule,
// a policy, an approval or a check is read only and names its source and the place it is changed. "Add rule" opens
// the same panel empty. A field's problem shows once the person tries to save, not before they type.

function CodingRuleFooter({ adding, busy, onClose, onSave }: {
  adding: boolean;
  busy: boolean;
  onClose: () => void;
  onSave: () => void;
}) {
  const locale = useLocale();
  return (
    <>
      <button type="button" className="admin-panel__action-btn" onClick={onClose}>{rulesText(locale, "Cancel")}</button>
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={busy}
        data-testid={adding ? "coding-rule-add" : "coding-rule-save"} onClick={onSave}>
        {rulesText(locale, adding ? "Add rule" : "Save rule")}</button>
    </>
  );
}

export function CodingRulePanel({
  row, rule, taken, busy = false, error = null, onClose, onSave, onRemove, onOpenEditPlace, children,
}: {
  // The row the panel shows; null when adding a rule.
  row: CodingRuleRow | null;
  // The Workspace rule behind the row, when this person may change it.
  rule: ToolRule | null;
  taken: string[];
  busy?: boolean;
  error?: string | null;
  onClose: () => void;
  onSave?: (rule: ToolRule) => void;
  onRemove?: () => void;
  onOpenEditPlace: (place: RuleEditPlace) => void;
  // A confirmation asked from the panel (Remove), rendered inside it.
  children?: ReactNode;
}) {
  const editable = !row || Boolean(rule && onSave);
  const [draft, setDraft] = useState<RuleDraft>(() => draftOf(rule));
  const [attempted, setAttempted] = useState(false);
  const problems = ruleDraftProblems(draft);
  const update = (patch: Partial<RuleDraft>) => setDraft((current) => ({ ...current, ...patch }));
  const locale = useLocale();
  const title = row ? row.what : rulesText(locale, "Add rule");
  const subtitle = row ? ruleText(row.rule) : undefined;

  const save = () => {
    setAttempted(true);
    if (problems.length || !onSave) return;
    onSave(savedRule(draft, rule, taken));
  };

  return (
    <SidePanel title={title} subtitle={subtitle} onClose={onClose} testId="coding-rule-panel"
      headerActions={row && editable && onRemove ? (
        <ActionMenu row={{ objectName: subtitle || title }} items={[
          { label: rulesText(locale, "Remove rule"), danger: true, onSelect: onRemove, testId: "coding-rule-remove" },
        ]} />
      ) : undefined}
      footer={editable ? <CodingRuleFooter adding={!row} busy={busy} onClose={onClose} onSave={save} /> : undefined}>
      {error ? <div className="work-area__error" role="alert">{error}</div> : null}
      {row && !editable ? <CodingRuleFacts row={row} onOpenEditPlace={onOpenEditPlace} /> : null}
      {editable ? (
        <CodingRuleForm row={row} rule={rule} draft={draft} update={update} shownProblems={attempted ? problems : []} />
      ) : null}
      {children}
    </SidePanel>
  );
}
