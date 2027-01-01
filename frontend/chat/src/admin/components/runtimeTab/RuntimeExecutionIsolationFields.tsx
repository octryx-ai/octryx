import { text as t, useLocale } from "../../../i18n/index";
import { RuntimeField, RuntimeSettingsGroup } from "./RuntimeSettingsGroup";
import type { RuntimeTabCtx } from "./types";

// The image and network of the command containers.
function RuntimeContainerFields({ ctx }: { ctx: RuntimeTabCtx }) {
  const {
    runtimeExecutionDockerImageDraft,
    runtimeExecutionDockerNetworkDraft,
    runtimeExecutionProviderDraft,
    setRuntimeExecutionDockerImageDraft,
    setRuntimeExecutionDockerNetworkDraft,
  } = ctx;
  const locale = useLocale();
  const docker = runtimeExecutionProviderDraft === "docker";

  return (
    <>
      <RuntimeField
        id="runtime-exec-image"
        label={t(locale, "Docker image", "Docker-Image")}
        help={docker ? t(locale, "Image each command container starts from.", "Image, aus dem jeder Befehls-Container startet.")
          : t(locale, "Used only when commands run in Docker.", "Wird nur verwendet, wenn Befehle in Docker laufen.")}
      >
        <input
          id="runtime-exec-image"
          className="admin-panel__input"
          value={runtimeExecutionDockerImageDraft}
          onChange={(e) => setRuntimeExecutionDockerImageDraft(e.target.value)}
          placeholder="python:3.11-slim"
        />
      </RuntimeField>
      <RuntimeField
        id="runtime-exec-network"
        label={t(locale, "Container network", "Container-Netzwerk")}
      >
        <select
          id="runtime-exec-network"
          className="admin-panel__input"
          value={runtimeExecutionDockerNetworkDraft}
          onChange={(e) =>
            setRuntimeExecutionDockerNetworkDraft(e.target.value as "none" | "bridge" | "host")
          }
        >
          <option value="none">{t(locale, "No network", "Kein Netzwerk")}</option>
          <option value="bridge">{t(locale, "Own network (bridge)", "Eigenes Netzwerk (bridge)")}</option>
          <option value="host">{t(locale, "The server's network (host)", "Netzwerk des Servers (host)")}</option>
        </select>
      </RuntimeField>
    </>
  );
}

// Where shell, CLI, kubectl and saved-script commands run.
export function RuntimeExecutionIsolationFields({ ctx }: { ctx: RuntimeTabCtx }) {
  const {
    runtimeExecutionAllowHostFallback,
    runtimeExecutionProviderDraft,
    setRuntimeExecutionAllowHostFallback,
    setRuntimeExecutionProviderDraft,
  } = ctx;

  const locale = useLocale();
  return (
    <RuntimeSettingsGroup
      title={t(locale, "Isolation", "Isolation")}
      purpose={t(locale, "Where shell, CLI, kubectl and saved-script commands run, and what they may reach.",
        "Wo Shell-, CLI-, kubectl- und gespeicherte Skriptbefehle laufen und was sie erreichen dürfen.")}
    >
      <div className="admin-form-grid">
        <RuntimeField id="runtime-exec-provider" label={t(locale, "Run commands on", "Befehle ausführen auf")}>
          <select
            id="runtime-exec-provider"
            className="admin-panel__input"
            value={runtimeExecutionProviderDraft}
            onChange={(e) => setRuntimeExecutionProviderDraft(e.target.value as "host" | "docker")}
          >
            <option value="host">{t(locale, "Host (no container)", "Host (kein Container)")}</option>
            <option value="docker">{t(locale, "Docker container", "Docker-Container")}</option>
          </select>
        </RuntimeField>
        <RuntimeContainerFields ctx={ctx} />
        <label className="admin-panel__checkbox">
          <input
            type="checkbox"
            checked={runtimeExecutionAllowHostFallback}
            onChange={(e) => setRuntimeExecutionAllowHostFallback(e.target.checked)}
          />
          <span>{t(locale, "Run on the host when Docker is unavailable", "Auf dem Host ausführen, wenn Docker nicht verfügbar ist")}</span>
        </label>
      </div>
    </RuntimeSettingsGroup>
  );
}
