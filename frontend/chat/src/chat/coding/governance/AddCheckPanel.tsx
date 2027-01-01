import { useLocale } from "../../../i18n/index";
import { FormSection } from "../../../layout/FormSection";
import { SidePanel } from "../../../layout/SidePanel";
import { CHECK_TYPES, type PipelineCheck } from "./codingRulesApi";
import { VALUE_FIELD, type NewCheck } from "./deliveryPipelineChecks";
import { pipelineText } from "./deliveryPipelineGerman";

// Create flow: a side panel over the dimmed page, labelled fields, Cancel + Add check at the bottom.
export function AddCheckPanel({ pipelineName, draft, error, onChange, onAdd, onClose }: {
  pipelineName: string | undefined;
  draft: NewCheck;
  error: string | null;
  onChange: (draft: NewCheck) => void;
  onAdd: () => void;
  onClose: () => void;
}) {
  const locale = useLocale();
  const t = (english: string) => pipelineText(locale, english);
  const valueField = VALUE_FIELD[draft.type];
  return (
    <SidePanel title={t("Add check")} subtitle={pipelineName} onClose={onClose}
      testId="add-check"
      footer={(
        <>
          <button type="button" className="admin-panel__action-btn" onClick={onClose}>{t("Cancel")}</button>
          <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" onClick={onAdd}>{t("Add check")}</button>
        </>
      )}>
      {error ? <div className="work-area__error" role="alert">{error}</div> : null}
      <FormSection title={t("Check")}>
        <label className="admin-panel__field"><span>{t("Check")}</span>
          <select className="admin-panel__input" value={draft.type} onChange={(event) => onChange({ ...draft, type: event.target.value, value: "" })}>
            {Object.entries(CHECK_TYPES).map(([type, label]) => <option key={type} value={type}>{t(label)}</option>)}
          </select></label>
        <label className="admin-panel__field"><span>{t("When it fails")}</span>
          <select className="admin-panel__input" value={draft.effect} onChange={(event) => onChange({ ...draft, effect: event.target.value as PipelineCheck["effect"] })}>
            <option value="warn">{t("Warn")}</option>
            <option value="review">{t("Reviewer must confirm")}</option>
            <option value="block">{t("Block")}</option>
          </select></label>
        {valueField ? (
          <label className="admin-panel__field"><span>{t(valueField.label)}</span>
            <input className="admin-panel__input" value={draft.value} onChange={(event) => onChange({ ...draft, value: event.target.value })} /></label>
        ) : null}
      </FormSection>
    </SidePanel>
  );
}
