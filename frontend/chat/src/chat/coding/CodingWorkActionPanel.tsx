import { text, useLocale } from "../../i18n/index";
import { detailText } from "./codingDetailGerman";
import type { CodingWorkAction, ListedEntries } from "./codingWorkActionModel";

// The guided Coding-to-Work handoff: why coding cannot continue, and the exact place in
// Work that resolves it. Built only from `codingWorkAction`; it never approves, edits or starts.
export function CodingWorkActionPanel({ action }: { action: CodingWorkAction }) {
  const locale = useLocale();
  if (action.state === "hidden") return null;
  if (action.state === "checking") {
    return (
      <section className="coding-execution-notice coding-work-action" aria-label={detailText(locale, "Work action")} aria-busy="true">
        <div>
          <strong>{action.title}</strong>
          <span>{action.message}</span>
        </div>
      </section>
    );
  }
  return (
    <section className="coding-execution-notice coding-work-action" aria-label={detailText(locale, "Work action")}>
      <div>
        <strong>{action.title}</strong>
        <span>{action.message}</span>
        <EntryList label="Open questions on the plan" entries={action.questions} />
        <EntryList
          label={action.state === "plan" ? "Other recorded blockers (not resolved by the plan)" : "Recorded blockers"}
          entries={action.blockers}
        />
        <span>{action.startHint}</span>
      </div>
      <div className="coding-execution-notice__actions">
        {action.planAction ? (
          <a className="work-area__button work-area__button--primary" href={action.planAction.href}>
            {action.planAction.label}
          </a>
        ) : (
          <a className="work-area__button work-area__button--primary" href={action.workItemHref}>
            {detailText(locale, "Open Work Item")}
          </a>
        )}
      </div>
    </section>
  );
}

function EntryList({ label, entries }: { label: string; entries: ListedEntries }) {
  const locale = useLocale();
  if (!entries.shown.length && !entries.unreadable) return null;
  const one = entries.unreadable === 1;
  return (
    <div aria-label={detailText(locale, label)}>
      <span>{detailText(locale, label)}</span>
      {entries.shown.length ? (
        <ul>
          {entries.shown.map((entry) => (
            <li key={entry}>{entry}</li>
          ))}
        </ul>
      ) : null}
      {entries.more ? <span>{text(locale, `and ${entries.more} more`, `und ${entries.more} weitere`)}</span> : null}
      {entries.unreadable ? (
        <span>{text(locale, `${entries.unreadable} recorded ${one ? "entry has" : "entries have"} no readable text`,
          `${entries.unreadable} ${one ? "erfasster Eintrag hat" : "erfasste Einträge haben"} keinen lesbaren Text`)}</span>
      ) : null}
    </div>
  );
}
