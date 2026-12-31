import { useState } from "react";
import { text as t, useLocale } from "../../../i18n/index";
import type { ReadJsonFn } from "../../hooks/useAdminRuntimeManagement.types";
import { RuntimeField, RuntimeSettingsGroup } from "./RuntimeSettingsGroup";
import type { RuntimeTabCtx } from "./types";

type CleanupResult = { deleted: string[]; skipped: string[] };

// "Run cleanup now" and what it answered.
function useWorkspaceCleanup({ readJson, setRuntimeWorkspaceCleanupBusy }: RuntimeTabCtx) {
  const locale = useLocale();
  const [message, setMessage] = useState<{ tone: "ok" | "error"; text: string } | null>(null);

  const runCleanup = async () => {
    setRuntimeWorkspaceCleanupBusy(true);
    setMessage(null);
    try {
      const result = await (readJson as ReadJsonFn)<CleanupResult>(
        "/admin/chat/api/panel/runtime-workspace/cleanup",
        { method: "POST", body: JSON.stringify({}) },
      );
      const skipped = result.skipped.length
        ? t(locale, `, ${result.skipped.length} skipped (still running)`, `, ${result.skipped.length} übersprungen (laufen noch)`) : "";
      setMessage({ tone: "ok", text: t(locale, `Deleted ${result.deleted.length} session folders${skipped}.`,
        `${result.deleted.length} Sitzungsordner gelöscht${skipped}.`) });
    } catch (err) {
      setMessage({
        tone: "error",
        text: err instanceof Error ? err.message
          : t(locale, "Failed to clean runtime workspaces", "Die Sitzungsordner konnten nicht bereinigt werden"),
      });
    } finally {
      setRuntimeWorkspaceCleanupBusy(false);
    }
  };

  return { message, runCleanup };
}

// Behaviour source: services/session/workspace_cleanup.py cleanup_expired_session_workspaces,
// run by the session-workspace cleanup worker and by "Run cleanup now".
export function RuntimeWorkspaceCleanupFields({ ctx }: { ctx: RuntimeTabCtx }) {
  const {
    runtimeWorkspaceCleanupBusy,
    runtimeWorkspaceMaxAgeDraft,
    setRuntimeWorkspaceMaxAgeDraft,
  } = ctx;
  const locale = useLocale();
  const { message, runCleanup } = useWorkspaceCleanup(ctx);

  return (
    <RuntimeSettingsGroup
      title={t(locale, "Cleanup", "Bereinigung")}
      purpose={t(locale, "Session folders older than the maximum age are deleted automatically; folders of running sessions are kept.",
        "Sitzungsordner, die älter als das Höchstalter sind, werden automatisch gelöscht; Ordner laufender Sitzungen bleiben erhalten.")}
    >
      <div className="admin-form-grid">
        <RuntimeField
          id="runtime-ws-max-age"
          label={t(locale, "Maximum age (hours)", "Höchstalter (Stunden)")}
          help={t(locale, "0 turns automatic cleanup off. Saved with the runtime settings.",
            "0 schaltet die automatische Bereinigung aus. Wird mit den Laufzeiteinstellungen gespeichert.")}
        >
          <input
            id="runtime-ws-max-age"
            className="admin-panel__input"
            type="number"
            min={0}
            max={8760}
            step={1}
            value={runtimeWorkspaceMaxAgeDraft}
            onChange={(e) => setRuntimeWorkspaceMaxAgeDraft(e.target.value)}
            placeholder="24"
          />
        </RuntimeField>
        <div className="runtime-group__inline-action">
          <button
            type="button"
            className="admin-panel__action-btn"
            disabled={runtimeWorkspaceCleanupBusy}
            onClick={() => void runCleanup()}
          >
            {runtimeWorkspaceCleanupBusy ? t(locale, "Cleaning…", "Wird bereinigt…") : t(locale, "Run cleanup now", "Jetzt bereinigen")}
          </button>
        </div>
      </div>
      {message ? (
        <div
          className={message.tone === "ok" ? "admin-panel__success" : "admin-panel__error"}
          role={message.tone === "ok" ? "status" : "alert"}
        >
          {message.text}
        </div>
      ) : null}
    </RuntimeSettingsGroup>
  );
}
