import { text as t, useLocale } from "../../../i18n/index";
import { effectiveApprovals, riskLabel, riskRuleText, toolLabel, type ApprovalPolicy } from "./toolApprovalsModel";

// The rule that applies once the open form is saved: the default, plus what the Workspace adds.
export function EffectiveApprovals({ workspace, mode, defaults, draft, stored }: {
  workspace: boolean;
  mode: "inherit" | "add";
  defaults: ApprovalPolicy;
  draft: ApprovalPolicy;
  stored: ApprovalPolicy;
}) {
  const locale = useLocale();
  const words = (values: string[]) => values.join(", ") || t(locale, "None", "Keine");
  const effective = workspace ? effectiveApprovals(defaults, mode === "add" ? draft : null) : draft;
  const dropped = workspace && mode === "inherit"
    ? [...stored.require_for_risks.map((risk) => riskRuleText(risk, locale)), ...stored.require_for_tools.map(toolLabel)] : [];
  return (
    <section className="setting-changes" aria-label={t(locale, "Effective after saving", "Wirksam nach dem Speichern")} data-testid="approval-effective">
      <strong className="setting-changes__title">{workspace
        ? t(locale, "Effective in this Workspace after saving", "Nach dem Speichern in diesem Arbeitsbereich wirksam")
        : t(locale, "Effective in every Workspace after saving", "Nach dem Speichern in jedem Arbeitsbereich wirksam")}</strong>
      <dl className="work-detail__kv">
        <dt>{t(locale, "Ask for risk", "Fragen bei Risiko")}</dt><dd>{words(effective.require_for_risks.map((risk) => riskLabel(risk, locale)))}</dd>
        <dt>{t(locale, "Always ask", "Immer fragen")}</dt><dd>{words(effective.require_for_tools.map(toolLabel))}</dd>
        <dt>{t(locale, "Never ask", "Nie fragen")}</dt><dd>{words(effective.exempt_tools.map(toolLabel))}</dd>
      </dl>
      {dropped.length ? (
        <p className="sk-hint" data-testid="approval-removes-own">
          {t(locale, `Saving removes only this Workspace's own rules (${dropped.join(", ")}); the platform default stays.`,
            `Speichern entfernt nur die eigenen Regeln dieses Arbeitsbereichs (${dropped.join(", ")}); der Plattformstandard bleibt.`)}
        </p>
      ) : null}
    </section>
  );
}
