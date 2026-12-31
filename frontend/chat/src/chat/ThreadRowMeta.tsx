// The second line of a chat row: status, Workspace or device, message count of look-alikes, and the preview.
import type { ThreadSummary } from "../chatThreadTypes";
import { useLocale } from "../i18n/index";
import { ThreadDeviceBadge } from "./ThreadRowParts";
import { messageCountText, threadPreviewText, threadRowStatus } from "./threadRowSummary";

export function ThreadMatch({ text, query = "" }: { text: string; query?: string }) {
  const needle = query.trim().toLowerCase();
  const at = needle ? text.toLowerCase().indexOf(needle) : -1;
  if (at < 0) {
    return <>{text}</>;
  }
  const end = at + needle.length;
  return (
    <>
      {text.slice(0, at)}
      <mark className="thread-card__match">{text.slice(at, end)}</mark>
      {text.slice(end)}
    </>
  );
}

export function ThreadRowSummary({ thread, query = "", lookalike = false, workspaceName = "" }: {
  thread: ThreadSummary;
  query?: string;
  lookalike?: boolean;
  workspaceName?: string;
}) {
  const locale = useLocale();
  const status = threadRowStatus(thread, locale);
  const device = thread.executionTarget?.kind === "device" ? thread.executionTarget.deviceName : "";
  const preview = threadPreviewText(thread, query, locale);
  const number = lookalike && thread.threadNumber ? "#" + thread.threadNumber : "";
  const count = lookalike ? messageCountText(thread, locale) : "";
  if (!number && !status && !device && !preview && !workspaceName) {
    return null;
  }
  return (
    <span className="thread-card__summary">
      {status ? (
        // The row's status icon already names it to assistive technology.
        <span className={`thread-card__state thread-card__state--${status.kind}`} aria-hidden="true">
          {status.label}
        </span>
      ) : null}
      {workspaceName ? <span className="thread-card__context">{workspaceName}</span> : null}
      {device ? <ThreadDeviceBadge deviceName={device} /> : null}
      {number ? <span className="thread-card__count">{number}</span> : null}
      {count && count !== preview ? <span className="thread-card__count">{count}</span> : null}
      {preview ? (
        <span className="thread-card__preview"><ThreadMatch text={preview} query={query} /></span>
      ) : null}
    </span>
  );
}
