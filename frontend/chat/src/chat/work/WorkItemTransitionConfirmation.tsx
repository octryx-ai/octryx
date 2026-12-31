import { text, type Locale } from "../../i18n/index";
import type { WorkTransitionPreview } from "../../features/work/workSyncWorkflowTypes";
import { sourceAtStart, sourceInText } from "./incident/workSourceModel";
import type { WorkItem } from "./workItemTypes";
import { germanSource } from "./WorkItemDetailText";
import type { RefusalView } from "./WorkItemTransitionText";
import type { TransitionPlan } from "./workTransitionModel";

export type Busy = "preview" | "apply" | null;

type SourceType = WorkItem["source_type"];

function germanStart(sourceType: SourceType): string {
  const name = germanSource(sourceType).nominative;
  return name.charAt(0).toUpperCase() + name.slice(1);
}

function Offers({ offers, sourceType, locale }: { offers: string[]; sourceType: SourceType; locale: Locale }) {
  return (
    <>
      <p>{text(locale, `${sourceAtStart(sourceType)} offers from the issue's current status:`,
        `${germanStart(sourceType)} bietet im aktuellen Status an:`)}</p>
      <ul className="work-detail__object-list">{offers.map((offer) => <li key={offer}>{offer}</li>)}</ul>
    </>
  );
}

export function TransitionConfirmation({ item, preview, plan, label, busy, apply, reset, locale }: {
  item: WorkItem;
  preview: WorkTransitionPreview;
  plan: TransitionPlan;
  label: (key: string) => string;
  busy: Busy;
  apply: () => Promise<void>;
  reset: () => void;
  locale: Locale;
}) {
  const target = text(locale, sourceInText(item.source_type), germanSource(item.source_type).dative);
  const applyLabel = plan.writesToSource
    ? text(locale, `Apply and write to ${target}`, `Anwenden und in ${target} schreiben`)
    : text(locale, "Apply in Octryx", "In Octryx anwenden");
  return (
    <div className="work-transition__block" role="group" data-testid="transition-confirmation"
      aria-label={text(locale, "Confirm the transition", "Übergang bestätigen")}>
      <p className="work-transition__heading" data-testid="transition-heading">
        {label(preview.from_state)} → {label(preview.to_state)}
      </p>
      {plan.blocked ? (
        <div className="work-area__error work-transition__block" role="alert" data-testid="transition-blocked">
          <p>{plan.blocked}</p>
          {plan.offers.length ? <Offers offers={plan.offers} sourceType={item.source_type} locale={locale} /> : null}
        </div>
      ) : plan.writesToSource ? (
        <>
          <p>{text(locale, `Written to ${target} ${item.source_key}:`, `Wird in ${target} ${item.source_key} geschrieben:`)}</p>
          <ul className="work-detail__object-list" data-testid="transition-effects">
            {plan.effects.map((effect, index) => <li key={`${effect.kind}-${index}`}>{effect.text}</li>)}
          </ul>
        </>
      ) : (
        <p className="work-detail__empty" data-testid="transition-local">{plan.localReason}</p>
      )}
      {plan.conflict ? <p className="work-area__error" role="alert">{plan.conflict}</p> : null}
      <div className="work-detail__confirm-actions">
        <button type="button" className="work-area__button is-active" disabled={busy !== null || Boolean(plan.conflict) || Boolean(plan.blocked)}
          onClick={() => void apply()}>
          {busy === "apply" ? text(locale, "Applying…", "Wird angewendet…") : applyLabel}
        </button>
        <button type="button" className="work-area__button" disabled={busy !== null} onClick={reset}>
          {text(locale, "Cancel", "Abbrechen")}
        </button>
      </div>
    </div>
  );
}

export function TransitionRefusal({ refusal, sourceType, locale }: { refusal: RefusalView; sourceType: SourceType; locale: Locale }) {
  return (
    <div className="work-area__error work-transition__block" role="alert" data-testid="transition-refusal">
      <p>{text(locale, "Not applied: ", "Nicht angewendet: ")}{refusal.text}</p>
      {refusal.offers?.length ? <Offers offers={refusal.offers} sourceType={sourceType} locale={locale} /> : null}
      {refusal.offers && !refusal.offers.length ? (
        <p>{text(locale, `${sourceAtStart(sourceType)} offers no transition from the issue's current status.`,
          `${germanStart(sourceType)} bietet im aktuellen Status keinen Übergang an.`)}</p>
      ) : null}
    </div>
  );
}
