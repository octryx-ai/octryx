import type { WorkAutomationProps } from "../workTypes";

export function ServiceNowAutomation({ settings, say, update, notWithSeat }: WorkAutomationProps) {
  return (
    <label className="incident-settings__row">
      <input type="checkbox" checked={settings.newIncidents} disabled={!settings.canEdit} data-testid="auto-servicenow"
        onChange={(event) => update({ newIncidents: event.target.checked })} />
      {say("Analyse new ServiceNow incidents automatically (at most once per item in 24 hours; never closed items)",
        "Neue ServiceNow-Incidents automatisch analysieren (höchstens einmal pro Vorgang in 24 Stunden; nie geschlossene Vorgänge)")}
      {notWithSeat}
    </label>
  );
}
