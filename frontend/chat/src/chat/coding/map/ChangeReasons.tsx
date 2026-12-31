import { formatLocaleNumber, text, useLocale } from "../../../i18n/index";
import type { ChangeInsight, RationaleExcerpt } from "./api";
import { insightWord } from "./changeInsightWords";
import { documentedReasons, type DocumentedReason } from "./changeRationale";
import { shortRevision } from "./codeMapModel";
import { InsightSourceLink } from "./InsightSourceLink";
import { RepositoryName } from "./RepositoryName";
import { labelOf, type RepositoryLabels } from "./repositoryNames";
import { Paged } from "./SystemMapDetails";

const KINDS: Record<RationaleExcerpt["kind"], readonly [english: string, german: string]> = {
  problem: ["Problem", "Problem"],
  cause: ["Cause", "Ursache"],
  decision: ["Decision", "Entscheidung"],
};

/** Quotes from linked work items or GitHub issues, word for word. Without any quote nothing is shown. */
export function ChangeReasons({ insights, workspaceId, labels }: {
  insights: ChangeInsight[]; workspaceId: string; labels: RepositoryLabels;
}) {
  const locale = useLocale();
  const reasons = documentedReasons(insights);
  if (!reasons.length) return null;
  const title = text(locale, "Documented why", "Dokumentierte Gründe");
  return (
    <details className="code-map__more code-map__insights" data-testid="change-reasons" open>
      <summary>{`${title}: ${formatLocaleNumber(locale, reasons.length)}`}</summary>
      <Paged items={reasons} label={title}>
        {(reason) => <Reason reason={reason} workspaceId={workspaceId} labels={labels} />}
      </Paged>
    </details>
  );
}

function Reason({ reason, workspaceId, labels }: { reason: DocumentedReason; workspaceId: string; labels: RepositoryLabels }) {
  const locale = useLocale();
  const [first, ...others] = reason.traces;
  const more = text(locale, "More places in the history", "Weitere Stellen in der Historie");
  return (
    <div className="code-map__insight" data-testid="change-reason">
      <strong>{reason.exact ? text(locale, "Named in this commit", "In diesem Commit genannt")
        : text(locale, "Earlier context", "Früherer Kontext")}{" · "}{reason.ticket}</strong>
      <InsightSourceLink insight={first} workspaceId={workspaceId} />
      {reason.excerpts.map(({ kind, quote, line }) => (
        <div key={JSON.stringify([kind, line, quote])}>
          <span className="code-map__muted">{text(locale, ...KINDS[kind])}{" · "}{reason.issue ? "GitHub · " : null}
            {text(locale, `Description, line ${formatLocaleNumber(locale, line)}`, `Beschreibung, Zeile ${formatLocaleNumber(locale, line)}`)}</span>
          <Excerpt quote={quote} />
        </div>
      ))}
      <Trace insight={first} labels={labels} />
      {others.length ? (
        <details>
          <summary>{`${more}: ${formatLocaleNumber(locale, others.length)}`}</summary>
          <Paged items={others} label={more}>{(item) => <Trace insight={item} labels={labels} />}</Paged>
        </details>
      ) : null}
    </div>
  );
}

/** Names the commit of the change and, when it differs, the inspected revision of the file. */
function Trace({ insight, labels }: { insight: ChangeInsight; labels: RepositoryLabels }) {
  const locale = useLocale();
  const { repository, path, revision, commit } = insight;
  return (
    <span className="code-map__muted" data-testid="change-reason-trace">
      {insightWord(locale, insight)}{": "}<RepositoryName label={labelOf(labels, repository)} />{" · "}<code>{path}</code>
      {commit ? <>{" · "}<code title={commit}>{shortRevision(commit)}</code></> : null}
      {commit === revision ? null : <>{" · "}{text(locale, "File inspected at", "Datei untersucht bei")}{" "}
        <code title={revision}>{shortRevision(revision)}</code></>}
    </span>
  );
}

/** Show readable wiki text while keeping the exact source available. Never interpret HTML. */
function Excerpt({ quote }: { quote: string }) {
  const locale = useLocale();
  const readable = quote
    .replace(/\{\{\{\}([^{}\r\n]+)\{\}\}\}/g, "$1")
    .replace(/\{\{([^{}\r\n]+)\}\}/g, "$1")
    .replace(/(^|\s)\*([^*\s][^*\r\n]{0,90})\*(?=\s|[.,:;)]|$)/g, "$1$2")
    .replace(/^[ \t]*[#*] /gm, "• ");
  return (
    <>
      <blockquote className="code-map__quote">{readable}</blockquote>
      {readable !== quote ? (
        <details>
          <summary>{text(locale, "Original text", "Originaltext")}</summary>
          <blockquote className="code-map__quote">{quote}</blockquote>
        </details>
      ) : null}
    </>
  );
}
