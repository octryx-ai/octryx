import { useEffect, useState } from "react";

import { text, useLocale } from "../../i18n/index";
import { loadOctryxInstall } from "./octryxInstallApi";
import { installErrorText, macosCommand, readOctryxInstall, unusableInstallText, windowsCommand } from "./octryxInstallModel";
import type { OctryxInstall } from "./octryxInstallModel";

type InstallProblem = { kind: "unusable" } | { kind: "request"; error: unknown };

// "Install octryx-claude": the copy-paste one-liners for this platform (and the selected Workspace), the
// prerequisites and the served client version. The installers verify the package checksum shown here; Claude Code
// itself is a prerequisite they never install. Windows runs the client in WSL2 (Claude Code's sandbox).
export function AgentsInstallClient({ workspaceId, load = loadOctryxInstall }: {
  workspaceId: string | null;
  load?: (workspaceId: string | null) => Promise<unknown>;
}) {
  const locale = useLocale();
  const [install, setInstall] = useState<OctryxInstall | null>(null);
  // The problem itself, not its sentence: the text follows a language switch.
  const [problem, setProblem] = useState<InstallProblem | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let current = true;
    setInstall(null);
    setProblem(null);
    load(workspaceId).then(
      (payload) => {
        if (!current) return;
        const read = readOctryxInstall(payload);
        if (read) setInstall(read);
        else setProblem({ kind: "unusable" });
      },
      (error: unknown) => { if (current) setProblem({ kind: "request", error }); },
    );
    return () => { current = false; };
  }, [workspaceId, load, attempt]);

  if (problem) {
    return (
      <div className="agents-install__problem">
        <p className="work-area__error" role="alert" data-testid="agents-install-error">
          {problem.kind === "unusable" ? unusableInstallText(locale) : installErrorText(problem.error, locale)}
        </p>
        <button type="button" className="admin-panel__action-btn" data-testid="agents-install-retry"
          onClick={() => setAttempt((count) => count + 1)}>{text(locale, "Try again", "Erneut versuchen")}</button>
      </div>
    );
  }
  if (!install) return <p className="agents-area__hint" role="status">{text(locale, "Loading install commands…", "Installationsbefehle werden geladen…")}</p>;
  return <InstallCommands install={install} workspaceId={workspaceId} />;
}

function InstallCommands({ install, workspaceId }: { install: OctryxInstall; workspaceId: string | null }) {
  const locale = useLocale();
  const python = install.requiresPython.replace(">=", "");
  return (
    <div className="agents-install" data-testid="agents-install">
      <p className="agents-area__hint">
        {text(locale,
          "Run the line for the developer's operating system in a terminal. It installs octryx-claude into the user's home (no admin rights), checks the package against the checksum below and opens the browser login",
          "Führen Sie die Zeile für das Betriebssystem der Entwicklerin oder des Entwicklers in einem Terminal aus. Sie installiert octryx-claude im Home-Verzeichnis (ohne Administratorrechte), prüft das Paket anhand der Prüfsumme unten und öffnet die Anmeldung im Browser")}
        {workspaceId ? text(locale, " with this Workspace preselected", ". Dieser Workspace ist dabei vorausgewählt") : ""}
        {text(locale, ". Plain ", ". Das normale ")}<code>claude</code>{text(locale, " and ", " und ")}<code>~/.claude</code>
        {text(locale, " stay untouched.", " bleiben unverändert.")}
      </p>
      <section className="admin-panel__card agents-install__os">
        <div className="admin-panel__section-header"><h2 className="agents-area__section-title">{text(locale, "macOS and Linux", "macOS und Linux")}</h2></div>
        <CommandLine command={install.macos} testId="agents-install-macos" />
        <p className="agents-area__hint">
          {text(locale, `Needs Claude Code, curl and Python ${python} or newer (or uv).`, `Benötigt Claude Code, curl und Python ${python} oder neuer (oder uv).`)}
        </p>
      </section>
      <section className="admin-panel__card agents-install__os">
        <div className="admin-panel__section-header"><h2 className="agents-area__section-title">Windows (PowerShell)</h2></div>
        <CommandLine command={install.windows} testId="agents-install-windows" />
        <p className="agents-area__hint">
          {text(locale, "Needs WSL2 with a Linux distribution (once, as administrator: ", "Benötigt WSL2 mit einer Linux-Distribution (einmalig, als Administrator: ")}
          <code>wsl --install</code>
          {text(locale,
            ") and Claude Code inside it: governed sessions require Claude Code's sandbox, which runs on Windows only in WSL2.",
            ") und darin Claude Code: Gesteuerte Sitzungen brauchen die Sandbox von Claude Code, die unter Windows nur in WSL2 läuft.")}
        </p>
      </section>
      <section className="admin-panel__card agents-install__os">
        <div className="admin-panel__section-header"><h2 className="agents-area__section-title">{text(locale, "Prerequisite: Claude Code", "Voraussetzung: Claude Code")}</h2></div>
        <CommandLine command="curl -fsSL https://claude.ai/install.sh | bash" testId="agents-install-claude" />
        <p className="agents-area__hint">
          {text(locale,
            "The official installer (macOS, Linux, WSL2). The octryx-claude installer checks for it and never installs it.",
            "Der offizielle Installer (macOS, Linux, WSL2). Der octryx-claude-Installer prüft nur, ob Claude Code vorhanden ist, und installiert es nie.")}
        </p>
      </section>
      <dl className="admin-panel__card agents-install__facts">
        <div><dt>{text(locale, "Client version", "Client-Version")}</dt><dd data-testid="agents-install-version">{install.version}</dd></div>
        <div><dt>{text(locale, "Package sha256", "Paket-SHA256")}</dt><dd><CommandLine command={install.sha256} testId="agents-install-sha256" /></dd></div>
        <div><dt>{text(locale, "Update", "Aktualisieren")}</dt><dd><code>{macosCommand(install, "update")}</code> · <code>{windowsCommand(install, "update")}</code></dd></div>
        <div>
          <dt>{text(locale, "Uninstall", "Deinstallieren")}</dt>
          <dd>
            <code>{macosCommand(install, "uninstall")}</code> · <code>{windowsCommand(install, "uninstall")}</code>
            {text(locale, " (add ", " (mit ")}<code>--purge</code> / <code>-Purge</code>
            {text(locale, " to also revoke the login)", " wird auch die Anmeldung widerrufen)")}
          </dd>
        </div>
      </dl>
    </div>
  );
}

function CommandLine({ command, testId }: { command: string; testId: string }) {
  const locale = useLocale();
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(command);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      // The command stays selectable when the clipboard is not available.
    }
  };
  return (
    <div className="agents-install__command">
      <code data-testid={testId}>{command}</code>
      <button type="button" className="admin-panel__action-btn" onClick={() => void copy()} data-testid={`${testId}-copy`}>
        {copied ? text(locale, "Copied", "Kopiert") : text(locale, "Copy", "Kopieren")}
      </button>
    </div>
  );
}
