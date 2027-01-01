import type { InputHTMLAttributes } from "react";

import { text, useLocale } from "../../i18n/index";
import { advancedField } from "./WorkItemRunText";
import { useWorkItemLimits, type Words } from "./useWorkItemLimits";
import { cascades } from "./workItemLimitsModel";
import type { WorkItem } from "./workItemTypes";

// Work item › Start workflow › Advanced: "Rounds per loop" and "Cost budget (USD)", saved together (the PUT replaces
// the item's limits). On an Epic or a Story the cost budget can also go to every child item, one PUT per child.
export function WorkItemLimitsFields({ item, onHasValue }: { item: WorkItem; onHasValue: (set: boolean) => void }) {
  const locale = useLocale();
  const { loop, changeLoop, cost, changeCost, cascade, setCascade, busy, errors, note, save } = useWorkItemLimits(item, onHasValue);

  return (
    <div className="work-run-start__limits" data-testid="work-run-limits">
      <LimitField id={`run-limit-${item.id}`} hintId={`run-limit-hint-${item.id}`} field={advancedField(locale, "loopLimit")}
        error={errors.loop} value={loop} onChange={changeLoop} input={{ type: "number", min: 1 }} />
      <LimitField id={`run-cost-${item.id}`} hintId={`run-cost-hint-${item.id}`} field={advancedField(locale, "costBudget")}
        error={errors.cost} value={cost} onChange={changeCost} input={{ type: "text", inputMode: "decimal" }}
        testId="work-run-cost-budget" />
      {cascades(item) ? (
        <label className="admin-panel__checkbox" data-testid="work-run-cost-cascade">
          <input type="checkbox" checked={cascade} onChange={(event) => setCascade(event.target.checked)} />
          {text(locale, "Also set for all child items", "Auch für alle untergeordneten Vorgänge setzen")}
        </label>
      ) : null}
      <div className="work-run-start__actions">
        <button type="button" className="work-area__button" disabled={busy} data-testid="work-run-limits-save"
          onClick={() => void save()}>
          {busy ? text(locale, "Saving…", "Wird gespeichert…") : text(locale, "Save run limits", "Lauflimits speichern")}
        </button>
      </div>
      {errors.save ? <p className="work-run-start__hint work-run-start__hint--error" role="alert">{errors.save(locale)}</p> : null}
      {note ? <p className="work-detail__empty" role="status">{note.text(locale)}</p> : null}
    </div>
  );
}

function LimitField({ id, hintId, field, error, value, onChange, input, testId }: {
  id: string;
  hintId: string;
  field: ReturnType<typeof advancedField>;
  error: Words | undefined;
  value: string;
  onChange: (value: string) => void;
  input: Pick<InputHTMLAttributes<HTMLInputElement>, "type" | "min" | "inputMode">;
  testId?: string;
}) {
  const locale = useLocale();
  return (
    <div className="admin-panel__field">
      <label htmlFor={id}>{field.label}</label>
      <input id={id} className="admin-panel__input" {...input} value={value}
        placeholder={field.placeholder} aria-invalid={error ? true : undefined} aria-describedby={hintId}
        data-testid={testId} onChange={(event) => onChange(event.target.value)} />
      <p id={hintId} className={`work-run-start__hint${error ? " work-run-start__hint--error" : ""}`}
        role={error ? "alert" : undefined}>
        {error?.(locale) ?? field.hint}
      </p>
    </div>
  );
}
