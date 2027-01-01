// Chooses which recorded change is reviewed: the Work item's run and its repositories, then the evidence behind it.
import "./changes.css";
import { formatLocaleDateTime, localTimeZone, text, useLocale, type Locale } from "../../../i18n/index";
import { MAX_REPOSITORIES, type ReadFailure, type RunOption } from "./changeReads";
import { ChangeCheckouts } from "./ChangeCheckouts";
import { failureText } from "./changeWords";
import type { Freshness, RunChanges } from "./useRunChanges";

function Failure({ title, failure, onRetry }: { title: string; failure: ReadFailure; onRetry: () => void }) {
  const locale = useLocale();
  return (
    <div className="coding-changes__failure" role="alert">
      <span>{title} {failureText(locale, failure)}</span>
      <button type="button" className="work-area__button" onClick={onRetry}>{text(locale, "Try again", "Erneut versuchen")}</button>
    </div>
  );
}

function runLabel(locale: Locale, run: RunOption): string {
  const parts = [run.title];
  if (run.updatedAt) parts.push(formatLocaleDateTime(locale, run.updatedAt, localTimeZone()));
  if (run.sample) parts.push(text(locale, "Sample run", "Beispiellauf"));
  return parts.join(" · ");
}

function RunChoice({ changes }: { changes: RunChanges }) {
  const locale = useLocale();
  const { runs } = changes;
  if (runs.state === "failed") {
    return <Failure title={text(locale, "Workflow runs:", "Workflow-Läufe:")} failure={runs.failure} onRetry={changes.retryRuns} />;
  }
  if (runs.state !== "ready") return <p role="status">{text(locale, "Loading workflow runs…", "Workflow-Läufe werden geladen…")}</p>;
  if (!runs.value.runs.length) {
    return (
      <p role="status">
        {text(locale, "No workflow run you can read is recorded for this Work item, so there is no recorded change to show.",
          "Für dieses Work Item ist kein für dich lesbarer Workflow-Lauf erfasst, daher gibt es keine erfasste Änderung.")}
      </p>
    );
  }
  return (
    <div className="coding-changes__field">
      <label>
        <span>{text(locale, "Workflow run", "Workflow-Lauf")}</span>
        <select value={changes.runId ?? ""} onChange={(event) => changes.selectRun(event.target.value)}>
          {runs.value.runs.map((run) => <option key={run.id} value={run.id}>{runLabel(locale, run)}</option>)}
        </select>
      </label>
      {runs.value.more ? (
        <p className="coding-changes__note">{text(locale, "Only the latest runs are listed.", "Nur die neuesten Läufe sind aufgeführt.")}</p>
      ) : null}
    </div>
  );
}

function RepositoryChoice({ changes }: { changes: RunChanges }) {
  const locale = useLocale();
  const { repositories, repositoryIds } = changes;
  if (repositories.state === "idle") return null;
  if (repositories.state === "failed") {
    return <Failure title="Repositories:" failure={repositories.failure} onRetry={changes.retryRepositories} />;
  }
  if (repositories.state === "loading") return <p role="status">{text(locale, "Loading repositories…", "Repositories werden geladen…")}</p>;
  const { repositories: offered, complete } = repositories.value;
  if (!offered.length) {
    return (
      <p role="status">
        {text(locale, "This run has no repository whose code you may read here. This does not say whether something changed.",
          "Dieser Lauf hat kein Repository, dessen Code du hier lesen darfst. Das sagt nichts darüber aus, ob sich etwas geändert hat.")}
      </p>
    );
  }
  const full = repositoryIds.length >= MAX_REPOSITORIES;
  return (
    <fieldset className="coding-changes__repositories">
      <legend>Repositories · {text(locale, `${repositoryIds.length} of ${offered.length} selected`,
        `${repositoryIds.length} von ${offered.length} ausgewählt`)}</legend>
      {offered.map((entry) => {
        const chosen = repositoryIds.includes(entry.repository_id);
        return (
          <label key={entry.repository_id}>
            <input type="checkbox" checked={chosen} disabled={!chosen && full} onChange={() => changes.toggleRepository(entry.repository_id)} />
            <span>
              {entry.repository}
              {entry.has_change_record ? null : <small>{text(locale, "no change recorded", "keine Änderung erfasst")}</small>}
            </span>
          </label>
        );
      })}
      {full ? (
        <p className="coding-changes__note">
          {text(locale, `At most ${MAX_REPOSITORIES} repositories are shown at once.`, `Höchstens ${MAX_REPOSITORIES} Repositories werden gleichzeitig gezeigt.`)}
        </p>
      ) : null}
      {complete ? null : (
        <p className="coding-changes__note">
          {text(locale, "The run has more sub-runs than were read, so repositories can be missing.",
            "Der Lauf hat mehr Unterläufe, als gelesen wurden; Repositories können fehlen.")}
        </p>
      )}
    </fieldset>
  );
}

function freshnessText(locale: Locale, freshness: Freshness): string {
  if (freshness === "checking") return text(locale, "Checking…", "Wird geprüft…");
  if (freshness === "current") return text(locale, "This is the current change.", "Das ist die aktuelle Änderung.");
  if (freshness === "stale") {
    return text(locale, "The change was updated since you opened it. You still see the earlier one.",
      "Die Änderung wurde seit dem Öffnen aktualisiert. Du siehst noch die frühere.");
  }
  if (freshness === "failed") return text(locale, "The check did not succeed.", "Die Prüfung ist fehlgeschlagen.");
  return "";
}

function ShownChange({ changes }: { changes: RunChanges }) {
  const locale = useLocale();
  const { view, freshness, repositories } = changes;
  if (view.state === "idle") {
    const choosable = repositories.state === "ready" && repositories.value.repositories.length > 0;
    return choosable ? <p role="status">{text(locale, "Choose at least one repository.", "Mindestens ein Repository auswählen.")}</p> : null;
  }
  if (view.state === "failed") {
    // A repository that is gone is offered no longer: the list is read again, not the same refused request.
    const retry = view.failure === "repository_unavailable" ? changes.retryRepositories : changes.reload;
    return <Failure title={text(locale, "Change:", "Änderung:")} failure={view.failure} onRetry={retry} />;
  }
  if (view.state === "loading") return <p role="status">{text(locale, "Loading the change…", "Änderung wird geladen…")}</p>;
  return (
    <>
      <ChangeCheckouts view={view.value} />
      <div className="coding-changes__freshness">
        {freshness === "stale" ? (
          <button type="button" className="work-area__button" onClick={changes.reload}>
            {text(locale, "Load the current change", "Aktuelle Änderung laden")}
          </button>
        ) : (
          <button type="button" className="work-area__button" disabled={freshness === "checking"} onClick={changes.checkFreshness}>
            {text(locale, "Check for a newer change", "Auf neuere Änderung prüfen")}
          </button>
        )}
        <span role="status">{freshnessText(locale, freshness)}</span>
      </div>
    </>
  );
}

export function ChangeSourcePanel({ changes }: { changes: RunChanges }) {
  const locale = useLocale();
  return (
    <section className="coding-changes" aria-label={text(locale, "Recorded change", "Erfasste Änderung")}>
      <RunChoice changes={changes} />
      <RepositoryChoice changes={changes} />
      <ShownChange changes={changes} />
    </section>
  );
}
