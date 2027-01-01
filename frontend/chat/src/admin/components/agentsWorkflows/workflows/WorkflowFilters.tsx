// The folded-away filters of the workflow list: capability class, scope and test flows.
import { useLocale } from "../../../../i18n/index";
import type { ScopeFilter } from "./workflowsModel";
import { classText, workflowWords } from "./workflowsText";

const CLASSES = ["read_only", "change", "deliver"];

type WorkflowFiltersProps = {
  capability: string;
  onCapability: (capability: string) => void;
  scope: ScopeFilter;
  onScope: (scope: ScopeFilter) => void;
  showTestFlows: boolean;
  onShowTestFlows: (show: boolean) => void;
};

export function WorkflowFilters({
  capability, onCapability, scope, onScope, showTestFlows, onShowTestFlows,
}: WorkflowFiltersProps) {
  const locale = useLocale();
  const words = workflowWords(locale);
  return (
    <div className="aw-toolbar" id="workflows-filters" role="group" aria-label={words.filters}>
      <select className="admin-users__toolbar-select" value={capability} aria-label={words.capability}
        onChange={(event) => onCapability(event.target.value)}>
        <option value="">{words.anyClass}</option>
        {CLASSES.map((value) => <option key={value} value={value}>{classText(locale, value)}</option>)}
      </select>
      <select className="admin-users__toolbar-select" value={scope} aria-label={words.scope}
        onChange={(event) => onScope(event.target.value as ScopeFilter)}>
        <option value="all">{words.scopeAll}</option>
        <option value="global">{words.scopeGlobal}</option>
        <option value="workspace">{words.scopeWorkspace}</option>
      </select>
      <label className="admin-panel__checkbox">
        <input type="checkbox" checked={showTestFlows} onChange={(event) => onShowTestFlows(event.target.checked)} />
        <span>{words.showTestFlows}</span>
      </label>
    </div>
  );
}
