import { useLocale } from "../../i18n/index";
import { detailText } from "./codingDetailGerman";
import { blockedExecutionMessage, type CodingExecutionNoticeData } from "./codingExecutionNoticeModel";

export function CodingExecutionNotice({ notice }: { notice: CodingExecutionNoticeData }) {
  const locale = useLocale();
  return (
    <div className="coding-execution-notice" role="status">
      <div>
        <strong>{detailText(locale, notice.title)}</strong>
        <span>{blockedExecutionMessage(notice.blocked, locale)}</span>
      </div>
      <div className="coding-execution-notice__actions">
        {notice.workUrl ? (
          <a className="work-area__button work-area__button--primary" href={notice.workUrl}>
            {detailText(locale, "Open Work Item")}
          </a>
        ) : null}
        {notice.codingUrl ? (
          <a className="work-area__button" href={notice.codingUrl}>
            {detailText(locale, "Keep Coding View")}
          </a>
        ) : null}
      </div>
    </div>
  );
}
