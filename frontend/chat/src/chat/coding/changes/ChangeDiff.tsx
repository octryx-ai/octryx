// One file's recorded diff, exactly the hunks the server sent. The lines between hunks are not known and are never filled in.
import { text, useLocale, type Locale } from "../../../i18n/index";
import { changeCounts, fileStatusText, withheldText } from "./changeWords";
import type { ChangeOrigin } from "./reviewTargets";
import type { ChangeFile, ChangeHunk, ChangeLine } from "./types";

const SIGNS: Record<ChangeLine["kind"], string> = { added: "+", removed: "−", context: "" };

function kindText(locale: Locale, kind: ChangeLine["kind"]): string {
  if (kind === "added") return text(locale, "added", "hinzugefügt");
  return kind === "removed" ? text(locale, "removed", "entfernt") : "";
}

function Line({ line }: { line: ChangeLine }) {
  const locale = useLocale();
  return (
    <tr className={`coding-diff__line is-${line.kind}`}>
      <td className="coding-diff__number">{line.old}</td>
      <td className="coding-diff__number">{line.new}</td>
      <td className="coding-diff__sign">
        <span aria-hidden="true">{SIGNS[line.kind]}</span>
        <span className="coding-changes__spoken">{kindText(locale, line.kind)}</span>
      </td>
      <td className="coding-diff__code" dir="ltr" translate="no">
        {line.text}
        {line.truncated ? <em translate="yes"> {text(locale, "[line shortened]", "[Zeile gekürzt]")}</em> : null}
      </td>
    </tr>
  );
}

function Hunk({ hunk }: { hunk: ChangeHunk }) {
  const locale = useLocale();
  return (
    <tbody>
      <tr className="coding-diff__hunk">
        <th colSpan={4} scope="rowgroup">
          {text(locale, `From line ${hunk.old_start} (old), ${hunk.new_start} (new)`, `Ab Zeile ${hunk.old_start} (alt), ${hunk.new_start} (neu)`)}
          {hunk.heading ? <code translate="no"> {hunk.heading}</code> : null}
        </th>
      </tr>
      {hunk.lines.map((line, index) => <Line key={index} line={line} />)}
      {hunk.truncated ? (
        <tr className="coding-diff__hunk">
          <td colSpan={4}>{text(locale, "More lines of this section are not shown.", "Weitere Zeilen dieses Abschnitts werden nicht gezeigt.")}</td>
        </tr>
      ) : null}
    </tbody>
  );
}

export function ChangeDiff({ file, origin, planned }: { file: ChangeFile; origin: ChangeOrigin; planned: boolean }) {
  const locale = useLocale();
  const path = file.new_path ?? file.old_path;
  const name = path ?? text(locale, "Path not shown", "Pfad nicht angezeigt");
  const moved = file.old_path !== null && file.new_path !== null && file.old_path !== file.new_path;
  return (
    <section className="coding-diff" aria-label={text(locale, `Recorded diff: ${name}`, `Erfasstes Diff: ${name}`)}>
      <header className="coding-diff__head">
        <strong>{moved ? `${file.old_path} → ${file.new_path}` : name}</strong>
        <small>
          {[origin.repository, fileStatusText(locale, file.status), changeCounts(locale, file),
            planned ? text(locale, "planned", "geplant") : text(locale, "not planned", "nicht geplant")].join(" · ")}
        </small>
      </header>
      {file.withheld ? <p className="coding-diff__note">{withheldText(locale, file.withheld)}</p> : null}
      {!file.withheld && !file.hunks.length ? (
        <p className="coding-diff__note">
          {text(locale, "No changed lines are recorded for this file (an empty file or a change of its mode or name).",
            "Für diese Datei sind keine geänderten Zeilen erfasst (leere Datei oder geänderter Modus oder Name).")}
        </p>
      ) : null}
      {file.hunks.length ? (
        <div className="coding-diff__scroll" role="region" tabIndex={0} aria-label={text(locale, `Changed lines: ${name}`, `Geänderte Zeilen: ${name}`)}>
          <table>
            <thead className="coding-changes__spoken">
              <tr>
                <th scope="col">{text(locale, "Old line", "Alte Zeile")}</th>
                <th scope="col">{text(locale, "New line", "Neue Zeile")}</th>
                <th scope="col">{text(locale, "Change", "Änderung")}</th>
                <th scope="col">Code</th>
              </tr>
            </thead>
            {file.hunks.map((hunk, index) => <Hunk key={index} hunk={hunk} />)}
          </table>
        </div>
      ) : null}
      <p className="coding-diff__note">
        {file.truncated ? `${text(locale, "Only part of this file's change is shown.", "Nur ein Teil der Änderung dieser Datei wird gezeigt.")} ` : null}
        {file.withheld ? null : text(locale, "Recognised secrets are hidden, so a line can differ from the file.",
          "Erkannte Geheimnisse sind ausgeblendet; eine Zeile kann daher von der Datei abweichen.")}
      </p>
    </section>
  );
}
