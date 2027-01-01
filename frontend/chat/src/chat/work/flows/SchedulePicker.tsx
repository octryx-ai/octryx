// The days, time and zone a flow runs at.
import { FlowField } from "./FlowSection";
import { useFlowText } from "./flowText";
import type { Days, Picked } from "./workFlowsModel";

export function SchedulePicker({ picked, onChange }: { picked: Picked; onChange: (next: Picked) => void }) {
  const { t } = useFlowText();
  return (
    <div className="work-flows__picker">
      <FlowField label={t("Days", "Tage")}>
        <select className="admin-users__toolbar-select" aria-label={t("Days", "Tage")} value={picked.days}
          onChange={(event) => onChange({ ...picked, days: event.target.value as Days })}>
          <option value="weekdays">{t("Mon–Fri", "Mo–Fr")}</option>
          <option value="every_day">{t("Every day", "Jeden Tag")}</option>
        </select>
      </FlowField>
      <FlowField label={t("Time", "Uhrzeit")}>
        <input className="admin-panel__input" aria-label={t("Time", "Uhrzeit")} type="time" value={picked.time}
          onChange={(event) => onChange({ ...picked, time: event.target.value })} />
      </FlowField>
      <FlowField label={t("Time zone", "Zeitzone")}>
        <input className="admin-panel__input" aria-label={t("Time zone", "Zeitzone")} value={picked.timezone} placeholder="Europe/Zurich"
          onChange={(event) => onChange({ ...picked, timezone: event.target.value })} />
      </FlowField>
    </div>
  );
}
