import { text as t, useLocale } from "../../../i18n/index";
import { RuntimeArtifactStoreFields } from "./RuntimeArtifactStoreFields";
import { RuntimeExecutionIsolationFields } from "./RuntimeExecutionIsolationFields";
import { RuntimeWorkspaceCleanupFields } from "./RuntimeWorkspaceCleanupFields";
import { RuntimeWorkspaceStorageFields } from "./RuntimeWorkspaceStorageFields";
import { executionModeChanged, executionModeSummary } from "./executionModeSummary";
import type { RuntimeTabCtx } from "./types";
import "./runtimeSections.css";

type RuntimeExecutionSectionProps = {
  ctx: RuntimeTabCtx;
};

// Execution & storage page: the effective mode first, then one labelled group
// per concern. Isolation, storage and cleanup are saved together, and only
// their keys are sent; the artifact store keeps its own narrow save.
export function RuntimeExecutionSection({ ctx }: RuntimeExecutionSectionProps) {
  const {
    handleSaveRuntimeSettings,
    runtimeExecutionAllowHostFallback,
    runtimeExecutionProviderDraft,
    runtimeSettings,
  } = ctx;
  const locale = useLocale();
  const effective = executionModeSummary(runtimeSettings, locale);
  const unisolated = effective.target === "Host";
  const pending = executionModeChanged(runtimeSettings, {
    execution_runtime_provider: runtimeExecutionProviderDraft,
    execution_runtime_allow_host_fallback: runtimeExecutionAllowHostFallback,
  });
  const pendingSummary = executionModeSummary({
    ...runtimeSettings,
    execution_runtime_provider: runtimeExecutionProviderDraft,
    execution_runtime_allow_host_fallback: runtimeExecutionAllowHostFallback,
  });

  return (
    <div className="admin-panel__subsection runtime-panel__card">
      <div className={`runtime-execution__mode${unisolated ? " runtime-execution__mode--warning" : ""}`} role="status">
        <div className="runtime-execution__mode-line">
          {unisolated ? <strong className="runtime-execution__mode-flag">{t(locale, "Warning:", "Warnung:")} </strong> : null}
          {t(locale, "Shell and scripts run on:", "Shell und Skripte laufen auf:")} <strong>{effective.target}</strong>
        </div>
        <div className="admin-panel__hint">{effective.detail}</div>
        {pending ? (
          <div className="admin-panel__hint">
            {t(locale, "Unsaved change: after saving, commands run on", "Nicht gespeicherte Änderung: Nach dem Speichern laufen Befehle auf")}{" "}
            <strong>{pendingSummary.target}</strong>.
          </div>
        ) : null}
      </div>

      <RuntimeExecutionIsolationFields ctx={ctx} />
      <RuntimeWorkspaceStorageFields ctx={ctx} />
      <RuntimeWorkspaceCleanupFields ctx={ctx} />

      <div className="admin-panel__form-actions">
        <button
          type="button"
          className="admin-panel__action-btn admin-panel__action-btn--primary"
          onClick={() => void handleSaveRuntimeSettings("execution")}
        >
          {t(locale, "Save runtime settings", "Laufzeiteinstellungen speichern")}
        </button>
      </div>

      <RuntimeArtifactStoreFields ctx={ctx} />
    </div>
  );
}
