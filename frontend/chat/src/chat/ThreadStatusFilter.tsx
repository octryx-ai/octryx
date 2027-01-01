import { text, useLocale } from "../i18n/index";
import { ThreadStatusIcon } from "./ThreadStatusIcon";
import { THREAD_STATUS_FILTERS } from "./threadStatus";
import {
  threadStatusFilterLabel,
  type ThreadStatusFilterValue,
  type ThreadStatusGroup,
  type ThreadStatusKind,
} from "./threadStatusText";

const GROUP_ICON: Record<ThreadStatusGroup, ThreadStatusKind> = {
  approval: "approval", attention: "attention", running: "running", problem: "error", idle: "idle",
};

/** Status groups that occur in the list, with their counts; pressing the active one shows all chats again. */
export function ThreadStatusFilter({ filter, counts, loaded, total, onChange }: {
  filter: ThreadStatusFilterValue;
  counts: Record<ThreadStatusFilterValue, number>;
  /** Loaded chats and all chats: the counts cover the loaded ones only. */
  loaded: number;
  total: number;
  onChange: (value: ThreadStatusFilterValue) => void;
}) {
  const locale = useLocale();
  if (!counts.all && filter === "all") {
    return null;
  }
  const options = THREAD_STATUS_FILTERS.filter((value) => value === "all" || value === filter || counts[value] > 0);
  return (
    <div className="thread-status-filter">
      <div className="thread-status-filter__options" role="group"
        aria-label={text(locale, "Filter chats by status", "Chats nach Status filtern")}>
        {options.map((value) => (
          <button key={value} type="button" data-testid={`thread-status-filter-${value}`} aria-pressed={value === filter}
            className={`thread-status-filter__option thread-status-filter__option--${value}`}
            onClick={() => onChange(value === filter ? "all" : value)}>
            {value === "all" ? null : <ThreadStatusIcon kind={GROUP_ICON[value]} />}
            <span>{threadStatusFilterLabel(value, locale)}</span>{" "}
            <span className="thread-status-filter__count">{counts[value]}</span>
          </button>
        ))}
      </div>
      {loaded < total ? (
        <div className="thread-status-filter__note">
          {text(locale, `Counts cover the ${loaded} loaded of ${total} chats`,
            `Gezählt: ${loaded} geladene von ${total} Chats`)}
        </div>
      ) : null}
    </div>
  );
}
