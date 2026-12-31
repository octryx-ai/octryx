import { text, useLocale } from "../../i18n/index";
import { useId, useState } from "react";
import { splitProducts } from "../../features/workspaceKnowledge/workspaceKnowledgeRequest";
import type { SourceRequest, TrustedSource } from "../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { FormSection } from "../../layout/FormSection";
import { SidePanel } from "../../layout/SidePanel";
import {
  MAX_PATTERN_CHARS,
  MAX_PRODUCTS,
  MAX_REASON_CHARS,
  existingEntry,
  patternProblem,
  redecisionWarning,
} from "./researchSourcePresenter";
import type { SourceDecision } from "./researchSourcePresenter";

function DecisionField({ id, decision, setDecision }: {
  id: string;
  decision: SourceDecision;
  setDecision: (decision: SourceDecision) => void;
}) {
  const locale = useLocale();
  return (
    <fieldset className="knowledge-research__decision">
      <legend>{text(locale, "Decision", "Entscheidung")}</legend>
      <label className="admin-panel__checkbox"><input type="radio" name={`${id}-decision`} checked={decision === "trusted"}
        onChange={() => setDecision("trusted")} /> {text(locale, "Approve: research may read this website", "Freigeben – die Recherche darf diese Website lesen")}</label>
      <label className="admin-panel__checkbox"><input type="radio" name={`${id}-decision`} checked={decision === "blocked"}
        onChange={() => setDecision("blocked")} /> {text(locale, "Block: nothing reads this website", "Sperren – die Recherche darf diese Website nicht lesen")}</label>
    </fieldset>
  );
}

function ScopeField({ id, scope, setScope }: {
  id: string;
  scope: TrustedSource["scope"];
  setScope: (scope: TrustedSource["scope"]) => void;
}) {
  const locale = useLocale();
  return (
    <label className="admin-panel__field" htmlFor={`${id}-scope`}>
      <span>{text(locale, "Applies to", "Gültig für")}</span>
      <select id={`${id}-scope`} className="admin-panel__input" value={scope}
        onChange={(event) => setScope(event.target.value as TrustedSource["scope"])}>
        <option value="workspace">{text(locale, "This workspace", "Diesen Workspace")}</option>
        <option value="platform">{text(locale, "All workspaces", "Alle Workspaces")}</option>
      </select>
    </label>
  );
}

function DetailsSection({ id, products, setProducts, tooManyProducts, reason, setReason }: {
  id: string;
  products: string;
  setProducts: (products: string) => void;
  tooManyProducts: boolean;
  reason: string;
  setReason: (reason: string) => void;
}) {
  const locale = useLocale();
  return (
    <FormSection title="Details">
      <label className="admin-panel__field" htmlFor={`${id}-products`}>
        <span>{text(locale, "Products (optional)", "Produkte (optional)")}</span>
        <input id={`${id}-products`} className="admin-panel__input" value={products} placeholder={text(locale, "Comma-separated", "Durch Kommas getrennt")}
          onChange={(event) => setProducts(event.target.value)} />
        {tooManyProducts ? <span className="knowledge-research__problem" role="alert">{text(locale, `At most ${MAX_PRODUCTS} products.`, `Höchstens ${MAX_PRODUCTS} Produkte.`)}</span> : null}
      </label>
      <label className="admin-panel__field" htmlFor={`${id}-reason`}>
        <span>{text(locale, "Reason (optional)", "Begründung (optional)")}</span>
        <textarea id={`${id}-reason`} className="admin-panel__input" rows={3} value={reason} maxLength={MAX_REASON_CHARS}
          onChange={(event) => setReason(event.target.value)} />
        <span className="admin-panel__note">{reason.length}/{MAX_REASON_CHARS} {text(locale, "characters", "Zeichen")}</span>
      </label>
    </FormSection>
  );
}

// "Add website": a side panel over the dimmed list with labelled fields and Cancel + the
// decision as the primary action at the bottom right. What a pattern covers and what an approval means is in the
// page help.
export function KnowledgeResearchSourceDrawer({ sources, mayEditPlatform, busy, onSave, onClose }: {
  sources: TrustedSource[];
  mayEditPlatform: boolean;
  busy: boolean;
  onSave: (request: SourceRequest) => void;
  onClose: () => void;
}) {
  const id = useId();
  const locale = useLocale();
  const [pattern, setPattern] = useState("");
  const [decision, setDecision] = useState<SourceDecision>("trusted");
  const [scope, setScope] = useState<TrustedSource["scope"]>("workspace");
  const [products, setProducts] = useState("");
  const [reason, setReason] = useState("");
  const problem = patternProblem(pattern, locale);
  const warning = redecisionWarning(existingEntry(sources, pattern, scope), decision, locale);
  const productList = splitProducts(products);
  const tooManyProducts = productList.length > MAX_PRODUCTS;
  const blocked = busy || (scope === "platform" && !mayEditPlatform) || Boolean(problem) || tooManyProducts || !pattern.trim();
  const submit = () => {
    if (blocked) return;
    onSave({ pattern: pattern.trim(), state: decision, scope, products: productList, reason: reason.trim() });
  };
  return (
    <SidePanel title={text(locale, "Add website", "Website hinzufügen")} onClose={onClose} testId="research-add-panel"
      footer={(
        <>
          <button type="button" className="admin-panel__action-btn" onClick={onClose}>{text(locale, "Cancel", "Abbrechen")}</button>
          <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={blocked}
            onClick={submit} data-testid="research-add-submit">
            {decision === "trusted" ? text(locale, "Approve website", "Website freigeben") : text(locale, "Block website", "Website sperren")}
          </button>
        </>
      )}>
      <FormSection title="Website">
        <label className="admin-panel__field" htmlFor={`${id}-pattern`}>
          <span>Website</span>
          <input id={`${id}-pattern`} className="admin-panel__input" required value={pattern} maxLength={MAX_PATTERN_CHARS}
            placeholder={text(locale, "Host or host/path", "Host oder Host/Pfad")}
            onChange={(event) => setPattern(event.target.value)} />
          {problem ? <span className="knowledge-research__problem" role="alert">{problem}</span> : null}
        </label>
        <DecisionField id={id} decision={decision} setDecision={setDecision} />
        {mayEditPlatform ? <ScopeField id={id} scope={scope} setScope={setScope} /> : null}
        {warning ? <p className="knowledge-research__warning" role="status">{warning}</p> : null}
      </FormSection>
      <DetailsSection id={id} products={products} setProducts={setProducts} tooManyProducts={tooManyProducts}
        reason={reason} setReason={setReason} />
    </SidePanel>
  );
}
