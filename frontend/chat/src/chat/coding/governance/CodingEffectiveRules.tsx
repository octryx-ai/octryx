import type { ReactNode } from "react";

import { ActionMenu } from "../../../features/workflowSurfaces/ActionMenu";
import { ConfirmDialog } from "../../../features/confirm/ConfirmDialog";
import type { ToolRule } from "../../../features/workspaceSettings/workspaceSettingsModel";
import { DataTable, type DataTableColumn } from "../../../layout/DataTable";
import { text, useLocale, type Locale } from "../../../i18n/index";
import { LoadingState } from "../../../layout/LoadingState";
import { rulesText, sourceName } from "./codingRulesGerman";
import { codingRuleRows, ruleText, type CodingRuleRow } from "./codingRulesTable";
import { CodingRulePanel } from "./CodingRulePanel";
import { useCodingEffectiveRules, type CodingRulesProps } from "./useCodingEffectiveRules";
import "./codingRules.css";

// Work › Coding rules: everything that limits the coding agent in one compact table, What / Rule /
// Applies to / Source, in words; a rule listed by more than one source is one row. A row opens the rule in the side
// panel: a Workspace command & file rule is changed there and removed with ⋯, by those who may edit the
// Workspace's rules; any other rule is read only and names its source and the place it is changed. "Add rule" (the
// page's primary action, `adding`) opens the same panel. Everything is saved the way Workspace settings › Coding tools
// & devices saves it (PUT …/coding with the whole rule list).
export function CodingEffectiveRules(props: CodingRulesProps & {
  workspaceName: string;
  adding?: boolean;
  // Whether this person may add a rule (Workspace admins and owners, platform admins).
  onEditableChange?: (editable: boolean) => void;
}) {
  const { adding = false, onAddingChange } = props;
  const page = useCodingEffectiveRules(props);
  const { rules, coding, error, notice, openKey, removing, saving, panelError, setOpenKey, setRemoving, setPanelError, workspaceRule } = page;

  const locale = useLocale();
  const t = (english: string) => rulesText(locale, english);

  if (error) return <div className="work-area__error" role="alert">{t(error)}</div>;
  if (!rules) return <LoadingState label={t("the rules")} />;
  const rows = codingRuleRows(rules, locale);
  const openRow = rows.find((row) => row.key === openKey) ?? null;
  const openRule = workspaceRule(openRow);
  const taken = coding?.toolRules.map((rule) => rule.id) ?? [];
  const confirmRemove = removing ? (
    <ConfirmDialog title={t("Remove this rule?")} confirmLabel={t("Remove rule")} busy={saving} error={panelError}
      onCancel={() => { setPanelError(null); setRemoving(null); }} onConfirm={() => void page.removeRule(removing)}>
      <p>{text(locale,
        `${removing.what}: ${ruleText(removing.rule)}. From the next tool call the coding agent is no longer stopped by it.`,
        `${removing.what}: ${ruleText(removing.rule)}. Ab dem nächsten Tool-Aufruf hält sie den Coding-Agenten nicht mehr auf.`)}</p>
    </ConfirmDialog>
  ) : null;
  return (
    <div className="coding-rules">
      {notice ? <div className="work-note" role="status">{t(notice)}</div> : null}
      <DataTable label={t("Coding rules")} columns={codingRuleColumns(locale)} rows={rows} rowKey={(row) => row.key}
        onOpen={(row) => { setPanelError(null); onAddingChange?.(false); setOpenKey(row.key); }} selectedKey={openKey}
        rowMenu={rows.some((row) => workspaceRule(row)) ? (row) => (workspaceRule(row) ? (
          <ActionMenu row={{ objectName: ruleText(row.rule) }} items={[
            { label: t("Edit rule"), onSelect: () => { setPanelError(null); setOpenKey(row.key); } },
            { label: t("Remove rule"), danger: true, onSelect: () => setRemoving(row) },
          ]} />
        ) : null) : undefined}
        testId="coding-rules-table" empty={{ text: t("No rule limits the coding agent in this Workspace.") }} />
      {/* A confirmation asked from the open panel sits inside it, so Escape closes only the confirmation. */}
      {adding && coding ? (
        <CodingRulePanel key="add" row={null} rule={null} taken={taken} busy={saving} error={panelError} onClose={page.closePanel}
          onSave={(rule) => void page.addRule(rule)} onOpenEditPlace={page.openEdit} />
      ) : openRow ? (
        <OpenRulePanel key={openRow.key} row={openRow} rule={openRule} taken={taken} busy={saving} error={panelError} page={page}>
          {removing ? confirmRemove : null}
        </OpenRulePanel>
      ) : null}
      {removing && !openRow ? confirmRemove : null}
    </div>
  );
}

// The open row's panel: read only, or changed and removed when it is the Workspace's own rule.
function OpenRulePanel({ row, rule, taken, busy, error, page, children }: {
  row: CodingRuleRow; rule: ToolRule | null; taken: string[]; busy: boolean; error: string | null; children: ReactNode;
  page: Pick<ReturnType<typeof useCodingEffectiveRules>, "closePanel" | "openEdit" | "changeRule" | "setRemoving">;
}) {
  return (
    <CodingRulePanel row={row} rule={rule} taken={taken} busy={busy} error={error}
      onClose={page.closePanel} onOpenEditPlace={(place) => { page.closePanel(); page.openEdit(place); }}
      onSave={rule ? (next) => void page.changeRule(rule, next) : undefined}
      onRemove={rule ? () => page.setRemoving(row) : undefined}>
      {children}
    </CodingRulePanel>
  );
}

// data-label is the visible label of a stacked cell on phones, so it follows the shown language like the header.
function codingRuleColumns(locale: Locale): DataTableColumn<CodingRuleRow>[] {
  const appliesTo = rulesText(locale, "Applies to");
  const source = rulesText(locale, "Source");
  return [
    { key: "what", header: rulesText(locale, "What"), nowrap: true, render: (row) => row.what },
    { key: "rule", header: rulesText(locale, "Rule"), grow: true, render: (row) => (
      <span className="coding-rules__text" title={row.pattern}>
        {row.rule.map((part, index) => (typeof part === "string"
          ? <span key={index}>{part}</span> : <code key={index} className="coding-rules__code">{part.code}</code>))}
      </span>
    ) },
    { key: "applies", header: appliesTo, nowrap: true,
      render: (row) => <span className="coding-rules__cell" data-label={appliesTo}>{row.appliesTo}</span> },
    { key: "source", header: source, nowrap: true,
      render: (row) => <span className="coding-rules__cell coding-rules__source" data-label={source}>
        {row.sources.map((name) => sourceName(locale, name)).join(" · ")}</span> },
  ];
}
