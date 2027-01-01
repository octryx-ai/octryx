import { useState, type ReactNode } from "react";

import { getLocale, useLocale } from "../../i18n/index";
import { cardText } from "./classificationGerman";
import { saveSeatSetting } from "./dataClassificationApi";
import { SeatModelListEditor } from "./SeatModelListEditor";
import type { WorkspaceClassification } from "./dataClassificationTypes";
import {
  ALLOWS_GOVERNED_EXPLANATION, ALLOWS_GOVERNED_LABEL, REQUIRES_GOVERNED_EXPLANATION, REQUIRES_GOVERNED_LABEL,
  SEAT_MODELS_EXPLANATION, SEAT_MODELS_LABEL, allowsGovernedBody, requiresGovernedBody,
  seatFlagValueText, seatModelsBody, seatModelsValueText, seatSettingErrorText, seatSettingSavedText,
  invalidSettingWarnings, seatFieldOfError, seatSettingsDisabled,
} from "./seatPolicyModel";
import type { SeatField, SeatPolicySettings as Settings, SeatSettingBody } from "./seatPolicyModel";

type Field = SeatField;
type Message = { field: Field; ok: boolean; text: string };

const WHAT: Record<Field, string> = {
  requiresGoverned: "the company-models-only setting",
  models: "the seat model list",
  allowsGoverned: "the company models setting for seat sessions",
};

function useSeatSettingSave(projectId: string, limits: Settings["limits"], onSaved: () => Promise<void>) {
  const [saving, setSaving] = useState<Field | null>(null);
  const [message, setMessage] = useState<Message | null>(null);

  const save = async (field: Field, body: SeatSettingBody) => {
    setSaving(field);
    setMessage(null);
    try {
      await saveSeatSetting(projectId, body);
      await onSaved();
      setMessage({ field, ok: true, text: cardText(getLocale(), seatSettingSavedText(body)) });
      return true;
    } catch (error) {
      const at = seatFieldOfError(error, field);
      setMessage({ field: at, ok: false, text: seatSettingErrorText(error, WHAT[at], limits, getLocale()) });
      return false;
    } finally {
      setSaving(null);
    }
  };
  return { saving, message, save };
}

function SeatFeedback({ field, message }: { field: Field; message: Message | null }) {
  if (message?.field !== field) return null;
  return (
    <p className={message.ok ? "admin-panel__success" : "workspace-classification__message"} role={message.ok ? "status" : "alert"}
      data-testid={`seat-setting-message-${field}`}>{message.text}</p>
  );
}

function SeatFlag({ testId, label, explanation, value, disabled, onChange, children }: {
  testId: string;
  label: string;
  explanation: string;
  value: boolean | null;
  disabled: boolean;
  onChange: (on: boolean) => void;
  children: ReactNode;
}) {
  const locale = useLocale();
  return (
    <div className="workspace-classification__seat" data-testid={testId}>
      <label className="admin-panel__checkbox">
        <input type="checkbox" data-testid={`${testId}-toggle`} checked={value === true} disabled={disabled}
          onChange={(event) => onChange(event.target.checked)} />
        {cardText(locale, label)}
        <span className="work-badge work-badge--neutral" data-testid={`${testId}-value`}>{cardText(locale, seatFlagValueText(value))}</span>
      </label>
      <p className="admin-panel__hint">{cardText(locale, explanation)}</p>
      {children}
    </div>
  );
}

// Three more seat keys under the two seat switches (Data classification card): "Only company models through the
// gateway", the Claude seat's model list, and company models in seat sessions, in this order. Each change saves one key at once
// (one PUT, one audit row); a refusal shows in words at its field. `busy` is the card's own save in progress.
// Loosening needs the server's `can_loosen` (seatBoundLocks); a Workspace admin or owner only tightens.
export function SeatPolicySettings({ projectId, model, settings, busy, onSaved }: {
  projectId: string;
  model: WorkspaceClassification;
  settings: Settings;
  busy: boolean;
  onSaved: () => Promise<void>;
}) {
  const locale = useLocale();
  const { saving, message, save } = useSeatSettingSave(projectId, settings.limits, onSaved);
  const disabled = seatSettingsDisabled(model, settings);
  const locked = busy || saving !== null;
  const models = settings.models ?? [];

  return (
    <>
      {invalidSettingWarnings(settings.invalid, locale).map((line) => (
        <p key={line} className="security-field-hint--attention" role="note" data-testid="seat-invalid-setting">{line}</p>
      ))}
      <SeatFlag testId="seat-requires-governed" label={REQUIRES_GOVERNED_LABEL} explanation={REQUIRES_GOVERNED_EXPLANATION}
        value={settings.requiresGoverned} disabled={locked || disabled.requiresGoverned}
        onChange={(on) => void save("requiresGoverned", requiresGovernedBody(on))}>
        <SeatFeedback field="requiresGoverned" message={message} />
      </SeatFlag>
      <div className="workspace-classification__seat" data-testid="seat-models">
        <div className="seat-models__head">
          <span className="seat-models__label">{cardText(locale, SEAT_MODELS_LABEL)}</span>
          <span className="work-badge work-badge--neutral" data-testid="seat-models-value">{cardText(locale, seatModelsValueText(settings))}</span>
        </div>
        <p className="admin-panel__hint">{cardText(locale, SEAT_MODELS_EXPLANATION)}</p>
        {settings.models === null ? <p className="admin-panel__hint" data-testid="seat-models-unknown">{cardText(locale, "The model list could not be loaded.")}</p> : (
          <SeatModelListEditor testId="seat-models" models={models} limits={settings.limits} canRemove={!disabled.models}
            canAdd={!disabled.addModels} locked={locked} saving={saving === "models"}
            placeholder={cardText(locale, "Model id, e.g. claude-haiku-5")} onSave={(next) => save("models", seatModelsBody(next))} />
        )}
        <SeatFeedback field="models" message={message} />
      </div>
      <SeatFlag testId="seat-allows-governed" label={ALLOWS_GOVERNED_LABEL} explanation={ALLOWS_GOVERNED_EXPLANATION}
        value={settings.allowsGoverned} disabled={locked || disabled.allowsGoverned}
        onChange={(on) => void save("allowsGoverned", allowsGovernedBody(on))}>
        <SeatFeedback field="allowsGoverned" message={message} />
      </SeatFlag>
    </>
  );
}
