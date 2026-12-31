// The evidence of each shown change: repository, run, exact commits, source, and everything the platform cannot prove.
import { formatLocaleNumber, text, useLocale, type Locale } from "../../../i18n/index";
import { reasonText, sourceText, uncertaintyText } from "./changeWords";
import type { ChangeCheckout, ChangeView } from "./types";

// Git's fixed ids for "no files at all" (SHA-1 and SHA-256): the base of a repository's first commit.
const EMPTY_TREES = [
  "4b825dc642cb6eb9a060e54bf8d69288fbee4904",
  "6ef19b41225c5369f1c104d45d8d85efa9b057b53b14b4b9b939dd74decc5321",
];

function Commit({ label, id, note }: { label: string; id: string | null; note?: string }) {
  if (!id) return null;
  return (
    <div>
      <dt>{label}</dt>
      <dd><code>{id}</code>{note ? ` ${note}` : null}</dd>
    </div>
  );
}

function fileCount(locale: Locale, checkout: ChangeCheckout): string {
  const total = formatLocaleNumber(locale, checkout.total_files);
  if (checkout.files_truncated) {
    const shown = formatLocaleNumber(locale, checkout.files.length);
    return text(locale, `${shown} of ${total} changed files listed`, `${shown} von ${total} geänderten Dateien aufgeführt`);
  }
  if (checkout.total_files === 0) return text(locale, "Recorded empty change: no file changed", "Erfasste leere Änderung: keine Datei geändert");
  return checkout.total_files === 1
    ? text(locale, "1 changed file", "1 geänderte Datei")
    : text(locale, `${total} changed files`, `${total} geänderte Dateien`);
}

function Checkout({ checkout, runId }: { checkout: ChangeCheckout; runId: string }) {
  const locale = useLocale();
  const available = checkout.state === "available";
  const headNote = available ? undefined : text(locale, "(could not be shown)", "(konnte nicht gezeigt werden)");
  return (
    <li className={available ? "coding-changes__checkout" : "coding-changes__checkout is-unavailable"}>
      <div className="coding-changes__checkout-head">
        <strong>{checkout.repository}</strong>
        <span>{available ? fileCount(locale, checkout) : text(locale, "Change unavailable", "Änderung nicht verfügbar")}</span>
      </div>
      {available ? null : (
        <p>
          {reasonText(locale, checkout.reason)}{" "}
          {text(locale, "This does not say whether something changed.", "Das sagt nichts darüber aus, ob sich etwas geändert hat.")}
        </p>
      )}
      <dl>
        {checkout.source ? <div><dt>{text(locale, "Source", "Quelle")}</dt><dd>{sourceText(locale, checkout.source)}</dd></div> : null}
        <Commit label={text(locale, "Base", "Basis")} id={checkout.base}
          note={checkout.base && EMPTY_TREES.includes(checkout.base) ? text(locale, "(empty tree)", "(leerer Stand)") : undefined} />
        <Commit label="Head" id={checkout.head} />
        {checkout.recorded_head !== checkout.head
          ? <Commit label={text(locale, "Recorded head", "Erfasster Head")} id={checkout.recorded_head} note={headNote} /> : null}
        {checkout.run_id !== runId ? <Commit label={text(locale, "Sub-run", "Unterlauf")} id={checkout.run_id} /> : null}
      </dl>
      {checkout.uncertainties.length ? (
        <ul className="coding-changes__uncertain" aria-label={text(locale, "Not proven", "Nicht belegt")}>
          {checkout.uncertainties.map((code) => <li key={code}>{uncertaintyText(locale, code)}</li>)}
        </ul>
      ) : null}
    </li>
  );
}

export function ChangeCheckouts({ view }: { view: ChangeView }) {
  const locale = useLocale();
  return (
    <>
      {view.complete ? null : (
        <p className="coding-changes__note">
          {text(locale, "The run has more sub-runs than were read, so changes can be missing.",
            "Der Lauf hat mehr Unterläufe, als gelesen wurden; Änderungen können fehlen.")}
        </p>
      )}
      <ul className="coding-changes__checkouts" aria-label={text(locale, "Changes by repository", "Änderungen nach Repository")}>
        {view.checkouts.map((checkout) => (
          <Checkout key={`${checkout.repository_id} ${checkout.run_id}`} checkout={checkout} runId={view.run_id} />
        ))}
      </ul>
    </>
  );
}
