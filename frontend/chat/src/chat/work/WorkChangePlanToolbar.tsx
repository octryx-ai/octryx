// The head of the Change Plan view (version, state, next step, New version) and the list of versions.

import { text, useLocale, type Locale } from "../../i18n/index";
import type { WorkChangePlan } from "./workChangePlanTypes";
import { planNextStep, planStatusWord, planTime } from "./workPlansText";

type Heading = { selected: WorkChangePlan | null; newest: WorkChangePlan | null; focusMissing: boolean; notLoaded: boolean };

function headingText(locale: Locale, { selected, newest, focusMissing, notLoaded }: Heading): { title: string; detail: string } {
  if (selected) {
    const state = `${planStatusWord(locale, selected.status)} · ${planTime(locale, selected.updated_at || selected.created_at)}`;
    const newer = newest && newest.id !== selected.id
      ? text(locale, ` · newest is v${newest.version}`, ` · neueste ist v${newest.version}`) : "";
    return { title: `Version ${selected.version}`, detail: state + newer };
  }
  if (focusMissing) {
    return { title: text(locale, "Requested plan not found", "Angeforderter Plan nicht gefunden"),
      detail: text(locale, "Choose a version below.", "Wählen Sie unten eine Version.") };
  }
  if (notLoaded) {
    return { title: text(locale, "Change Plans not loaded", "Änderungspläne nicht geladen"),
      detail: text(locale, "Whether this work item has a plan is unknown.", "Ob dieser Vorgang einen Plan hat, ist nicht bekannt.") };
  }
  return { title: text(locale, "No Change Plan", "Kein Änderungsplan"),
    detail: text(locale, "Generate a structured plan before code-changing execution.",
      "Erstellen Sie einen strukturierten Plan, bevor Code geändert wird.") };
}

export function PlanToolbar({ busyAction, hasPlans, onGenerate, ...heading }: Heading & {
  busyAction: string | null;
  hasPlans: boolean;
  // Absent for a reader: only the Work role generates plans.
  onGenerate?: () => void;
}) {
  const locale = useLocale();
  const { title, detail } = headingText(locale, heading);
  const nextStep = heading.selected ? planNextStep(locale, heading.selected.status) : "";
  return (
    <div className="work-change-plan__toolbar">
      <div>
        <strong>{title}</strong>
        <span>{detail}</span>
        {nextStep ? <span className="work-change-plan__next">{nextStep}</span> : null}
      </div>
      {onGenerate ? (
        <button type="button" className="work-area__button" onClick={onGenerate} disabled={Boolean(busyAction)}>
          {busyAction === "generate" ? text(locale, "Generating...", "Wird erstellt...")
            : hasPlans ? text(locale, "New version", "Neue Version") : text(locale, "Generate plan", "Plan erstellen")}
        </button>
      ) : null}
    </div>
  );
}

export function PlanVersions({ plans, selected, busyAction, onSelectPlan }: {
  plans: WorkChangePlan[];
  selected: WorkChangePlan | null;
  busyAction: string | null;
  onSelectPlan?: (planId: string) => void;
}) {
  const locale = useLocale();
  return (
    <div className="work-change-plan__versions" role="group"
      aria-label={text(locale, "Change Plan versions", "Versionen des Änderungsplans")}>
      {plans.map((plan) => {
        const label = `v${plan.version} · ${planStatusWord(locale, plan.status)}`;
        const current = plan.id === selected?.id;
        return onSelectPlan ? (
          <button key={plan.id} type="button" className={`work-area__button ${current ? "is-active" : ""}`}
            aria-pressed={current} disabled={Boolean(busyAction)} onClick={() => onSelectPlan(plan.id)}>
            {label}
          </button>
        ) : (
          <span key={plan.id}>{label}</span>
        );
      })}
    </div>
  );
}
