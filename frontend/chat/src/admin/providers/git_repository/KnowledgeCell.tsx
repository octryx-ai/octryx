import { accessModeOf, repositoryConnectionOf } from "../../../features/workspaceKnowledge/connectorConfig";
import { bytesText, gitScopeSummary } from "../../../features/workspaceKnowledge/gitRepositoryScope";
import { accessModeLabel } from "../../components/workspaceKnowledge/sources/sourceWords";
import type { Locale } from "../../../i18n/index";
import type { SourceConnector } from "../../../features/workspaceKnowledge/connectorTypes";
import { text, useLocale } from "../../../i18n/index";

const WRAP = { overflowWrap: "anywhere" } as const;

const SHORT_SHA = 12;

function FilterLine({ label, value }: { label: string; value: string | null | undefined }) {
  return value ? <div className="admin-panel__muted" style={WRAP}>{label} <code>{value}</code></div> : null;
}

// The file limits and the last synced commit of a Git repository; English is the summary's own wording.
function gitLines(locale: Locale, connector: SourceConnector): { limits: string; head: string } {
  const { scope } = connector;
  const summary = gitScopeSummary(scope);
  if (locale === "en") return { limits: summary.limits, head: summary.head };
  const limits = [
    typeof scope.max_files === "number" ? `höchstens ${scope.max_files} Dateien` : "",
    typeof scope.max_file_bytes === "number" ? `${bytesText(scope.max_file_bytes)} pro Datei` : "",
  ].filter(Boolean).join(", ");
  const head = scope.head_commit
    ? `synchronisiert bei ${scope.head_commit.slice(0, SHORT_SHA)}${scope.head_dirty ? " (mit lokalen Änderungen)" : ""}`
    : "noch nicht synchronisiert";
  return { limits, head };
}

// A Git repository connector: owner/repo at its ref, the connection and access mode when it is read through one, the
// globs, the file limits and the last synced commit.
export function Cell({ connector }: { connector: SourceConnector }) {
  const locale = useLocale();
  const summary = gitScopeSummary(connector.scope);
  const { limits, head } = gitLines(locale, connector);
  const connection = repositoryConnectionOf(connector);
  const mode = accessModeOf(connector);
  return (
    <>
      <div style={WRAP}>Repository <code>{summary.repository || "—"}</code></div>
      {connection ? (
        <div className="admin-panel__muted" style={WRAP} data-testid="scope-connection">
          {text(locale, "Connection", "Verbindung")} <code>{connection}</code>{mode ? ` · ${accessModeLabel(locale, mode)}` : ""}
        </div>
      ) : null}
      <FilterLine label="Ref" value={summary.ref} />
      <FilterLine label={text(locale, "Include", "Einschließen")} value={summary.include} />
      <FilterLine label={text(locale, "Exclude", "Ausschließen")} value={summary.exclude} />
      {limits ? <div className="admin-panel__muted">{limits}</div> : null}
      <div className="admin-panel__muted" style={WRAP}>{head}</div>
    </>
  );
}
