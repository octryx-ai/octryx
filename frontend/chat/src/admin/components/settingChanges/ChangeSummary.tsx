export type SettingChange = { label: string; before: string; after: string };

// What a save would change, old value beside new; nothing is rendered while there is nothing to compare.
export function ChangeSummary({ changes, title = "Changes not saved yet", testId }: {
  changes: SettingChange[];
  title?: string;
  testId?: string;
}) {
  if (!changes.length) return null;
  return (
    <section className="setting-changes" aria-label={title} data-testid={testId}>
      <strong className="setting-changes__title">{title}</strong>
      <ul className="setting-changes__list">
        {changes.map((change) => (
          <li key={change.label}>
            {change.label}: {change.before ? <><span className="setting-changes__old">{change.before}</span> → </> : null}
            <b>{change.after}</b>
          </li>
        ))}
      </ul>
    </section>
  );
}
