import type { ReactNode } from "react";
import { TableFrame } from "../../../foundry/TableFrame";
import { formatLocaleDate, localTimeZone, useLocale } from "../../../i18n/index";
import type { AnswerFeedbackItem, AnswerFeedbackSummary, FeedbackAspect } from "./feedbackApi";
import { feedbackCopy } from "./KnowledgeFeedbackCopy";

export function StackedTable({ caption, labels, children }: { caption: string; labels: string[]; children: ReactNode }) {
  return (
    <div className="admin-panel__table-wrap phase20-sources__stack">
      <TableFrame caption={caption} headings={labels.map((label) => ({ id: label, label }))}
        tableClass="admin-panel__table phase20-sources__table" hiddenClass="ds-visually-hidden">
        <tbody role="rowgroup">{children}</tbody>
      </TableFrame>
    </div>
  );
}

function AspectMarks({ item }: { item: AnswerFeedbackItem }) {
  const copy = feedbackCopy(useLocale());
  const entries = Object.entries(item.aspects) as Array<[FeedbackAspect, "liked" | "disliked"]>;
  if (!entries.length) return <span className="admin-panel__muted">–</span>;
  return (
    <div className="knowledge-page__marks">
      {entries.map(([aspect, verdict]) => (
        <span key={aspect} title={verdict === "liked" ? copy.liked : copy.disliked}
          className={`admin-panel__badge ${verdict === "liked" ? "admin-panel__badge--active" : "admin-panel__badge--danger"}`}>
          {verdict === "liked" ? "+" : "−"} {copy.aspect(aspect)}
        </span>
      ))}
    </div>
  );
}

function FeedbackText({ item }: { item: AnswerFeedbackItem }) {
  const copy = feedbackCopy(useLocale());
  if (item.memory_state === "forgotten") return <span className="admin-panel__muted">{copy.forgotten}</span>;
  if (!item.liked && !item.disliked) return <span className="admin-panel__muted">{copy.noText}</span>;
  return (
    <>
      {item.liked ? <div className="knowledge-page__quote"><strong>{copy.goodText}</strong> {item.liked}</div> : null}
      {item.disliked ? <div className="knowledge-page__quote"><strong>{copy.badText}</strong> {item.disliked}</div> : null}
    </>
  );
}

export function FeedbackSummary({ summary }: { summary: AnswerFeedbackSummary }) {
  const copy = feedbackCopy(useLocale());
  return (
    <div className="knowledge-page__summaries">
      <StackedTable caption={copy.byWorkflow} labels={[copy.workflow, copy.good, copy.bad]}>
        <tr role="row">
          <td role="cell" data-label={copy.workflow}><strong>{copy.all(summary.total)}</strong></td>
          <td role="cell" data-label={copy.good}>{summary.good}</td>
          <td role="cell" data-label={copy.bad}>{summary.bad}</td>
        </tr>
        {summary.by_workflow.map((entry) => (
          <tr key={entry.workflow_key ?? ""} role="row">
            <td role="cell" data-label={copy.workflow}>{entry.workflow_key ?? <span className="admin-panel__muted">{copy.noWorkflow}</span>}</td>
            <td role="cell" data-label={copy.good}>{entry.good}</td>
            <td role="cell" data-label={copy.bad}>{entry.bad}</td>
          </tr>
        ))}
      </StackedTable>
      <StackedTable caption={copy.byAspect} labels={[copy.aspectLabel, copy.liked, copy.disliked]}>
        {summary.by_aspect.map((entry) => (
          <tr key={entry.aspect} role="row">
            <td role="cell" data-label={copy.aspectLabel}>{copy.aspect(entry.aspect)}</td>
            <td role="cell" data-label={copy.liked}>{entry.liked}</td>
            <td role="cell" data-label={copy.disliked}>{entry.disliked}</td>
          </tr>
        ))}
      </StackedTable>
    </div>
  );
}

export function FeedbackTable({ items }: { items: AnswerFeedbackItem[] }) {
  const locale = useLocale();
  const copy = feedbackCopy(locale);
  const recorded = (item: AnswerFeedbackItem) => [item.recorded_by, formatLocaleDate(locale, item.updated_at, localTimeZone(), "")];
  return (
    <StackedTable caption={copy.items} labels={[copy.rating, copy.feedback, copy.aspects, copy.workflow, copy.answer]}>
      {items.map((item) => (
        <tr key={item.id} role="row">
          <td role="cell" data-label={copy.rating}>
            <span className={`admin-panel__badge ${item.rating === "good" ? "admin-panel__badge--active" : "admin-panel__badge--danger"}`}>
              {item.rating === "good" ? copy.good : copy.bad}
            </span>
          </td>
          <td role="cell" data-label={copy.feedback}><FeedbackText item={item} /></td>
          <td role="cell" data-label={copy.aspects}><AspectMarks item={item} /></td>
          <td role="cell" data-label={copy.workflow} className="admin-panel__muted">
            {item.workflow_key ?? copy.noWorkflow}
            {item.execution_profile_id ? <div>{item.execution_profile_id}</div> : null}
          </td>
          <td role="cell" data-label={copy.answer} className="admin-panel__muted">
            {item.session_link ? <a href={item.session_link} title={copy.message(item.message_id)}>{copy.openSession}</a> : null}
            <div>{[item.provider, item.model].filter(Boolean).join(" · ")}</div>
            <div>{recorded(item).filter(Boolean).join(" · ")}</div>
          </td>
        </tr>
      ))}
    </StackedTable>
  );
}
