import type { WorkAutomationProps } from "../workTypes";

export function JiraAutomation({ settings, say, update, notWithSeat }: WorkAutomationProps) {
  const readOnly = !settings.canEdit;
  return (
    <>
      <div className="incident-settings__row">
        <label className="incident-settings__row">
          <input type="checkbox" checked={settings.issueLabelOn} disabled={readOnly} data-testid="auto-jira"
            onChange={(event) => update({ issueLabelOn: event.target.checked })} />
          {say("Analyse Jira items with the label", "Jira-Vorgänge mit diesem Label analysieren")}{notWithSeat}
        </label>
        <input value={settings.issueLabel} disabled={readOnly || !settings.issueLabelOn} aria-label={say("Jira label", "Jira-Label")} data-testid="auto-jira-label"
          onChange={(event) => update({ issueLabel: event.target.value })} />
      </div>
      <label className="incident-settings__row">
        <input type="checkbox" checked={settings.askReporter} disabled={readOnly} data-testid="ask-reporter"
          onChange={(event) => update({ askReporter: event.target.checked })} />
        {say("Ask the Jira reporter the analysis' open questions as a comment (once per analysis; only where the Jira workflow writes back)",
          "Offene Fragen der Analyse als Kommentar an die meldende Person in Jira stellen (einmal pro Analyse; nur wo der Jira-Workflow zurückschreibt)")}
      </label>
    </>
  );
}
