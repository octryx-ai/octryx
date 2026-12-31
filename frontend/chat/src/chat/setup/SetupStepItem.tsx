import { resolveHelpDoc } from "../../help/helpDocs";
import { HELP_DOCS } from "../../help/helpLibrary";
import { text, useLocale, type Locale } from "../../i18n/index";
import { stepHref, type SetupStep } from "./setupGuideModel";
import { reasonText, STATE_DE, STEP_DE, TARGET_DE } from "./setupGuideText";

const MARK: Record<SetupStep["status"], { mark: string; words: string }> = {
  done: { mark: "✓", words: "Done" },
  open: { mark: "○", words: "Open" },
  attention: { mark: "!", words: "Needs attention" },
  skipped: { mark: "–", words: "Skipped" },
  unknown: { mark: "○", words: "" },
};

const PLATFORM_STEP_KEYS = new Set(["workspace", "models", "sso"]);

// The button names the page it opens when the server points a step elsewhere (Models → Default & fallback).
const TARGET_LABEL: Record<string, string> = { chatDevice: "Open chat", workspaceModels: "Open workspace models", modelOrder: "Open Default & fallback", providers: "Open Providers" };

/** Title, benefit sentence and the button of a step, from help/setup/<step>.md. */
function stepText(key: string) {
  const doc = resolveHelpDoc(HELP_DOCS, "setup", key);
  const body = doc?.page === key ? doc.body : "";
  const benefit = body.split("\n").find((line) => line.trim() && !line.startsWith("#")) ?? "";
  const link = /\[([^\]]+)\]\((\/chat\?[^)]+)\)/.exec(body);
  return { title: doc?.page === key ? doc.title : key, benefit, linkLabel: link?.[1] ?? "Open", link: link?.[2] ?? "/chat" };
}

function localizedStepText(step: SetupStep, locale: Locale) {
  const original = stepText(step.key);
  const [title, benefit, linkLabel] = STEP_DE[step.key];
  return locale === "de" ? { ...original, title, benefit, linkLabel } : original;
}

// A step's level in words. A Workspace step decided by a platform fact (a shared connection) says so.
function scopeLabel(step: { key: string; scope: string }, workspaceName: string, locale: Locale): string {
  if (locale === "de") return step.scope === "platform"
    ? PLATFORM_STEP_KEYS.has(step.key) ? "Plattform" : "Plattform · gemeinsam"
    : workspaceName ? `Arbeitsbereich ${workspaceName}` : "Arbeitsbereich";
  if (step.scope === "platform") return PLATFORM_STEP_KEYS.has(step.key) ? "Platform" : "Platform · shared";
  return workspaceName ? `Workspace ${workspaceName}` : "Workspace";
}

function StepCopy({ step, title, benefit, workspaceName }: {
  step: SetupStep;
  title: string;
  benefit: string;
  workspaceName: string;
}) {
  const locale = useLocale();
  return (
    <div className="setup-guide__copy">
      <div className="setup-guide__title">
        <strong>{title}</strong>
        {MARK[step.status].words ? <span className="setup-guide__state">{text(locale, MARK[step.status].words, STATE_DE[step.status])}</span> : null}
        <span className="setup-guide__scope">{scopeLabel(step, workspaceName, locale)}</span>
      </div>
      <p>{benefit}</p>
      {step.status === "attention" && step.reason ? <p className="setup-guide__reason" role="note">{reasonText(locale, step.reason)}</p> : null}
      {step.status === "done" && step.reason ? <p className="setup-guide__note">{reasonText(locale, step.reason)}</p> : null}
    </div>
  );
}

// One step of the Setup guide: its mark, its benefit and the button into the page where it is done.
export function SetupStepItem({ step, position, isNext, isAdmin, workspaceId, workspaceName, onToggleSkip }: {
  step: SetupStep;
  position: number;
  isNext: boolean;
  isAdmin: boolean;
  workspaceId: string;
  workspaceName: string;
  onToggleSkip: (key: string) => void;
}) {
  const locale = useLocale();
  const content = localizedStepText(step, locale);
  const targets = locale === "de" ? TARGET_DE : TARGET_LABEL;
  return (
    <li className={`setup-guide__step setup-guide__step--${step.status}`} data-step={step.key} data-status={step.status}>
      <span className="setup-guide__mark" aria-hidden="true">{step.status === "unknown" ? position : MARK[step.status].mark}</span>
      <StepCopy step={step} title={content.title} benefit={content.benefit} workspaceName={workspaceName} />
      <div className="setup-guide__actions">
        <a className={`admin-panel__action-btn${isNext ? " admin-panel__action-btn--primary" : ""}`}
          href={stepHref(content.link, step, workspaceId || null)}>
          {step.target ? targets[step.target] ?? content.linkLabel : content.linkLabel}
        </a>
        {(step.key === "roles" || step.key === "sso") && (step.status === "open" || step.status === "skipped") && isAdmin ? (
          <button type="button" className="admin-panel__action-btn" onClick={() => onToggleSkip(step.key)}>
            {step.status === "skipped" ? text(locale, "Resume", "Fortsetzen") : text(locale, "Skip for now", "Vorerst überspringen")}
          </button>
        ) : null}
      </div>
    </li>
  );
}
