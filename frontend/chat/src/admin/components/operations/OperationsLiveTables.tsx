import { lastSeen, liveState } from "./liveText";
import { useOpsText } from "../observability/opsText";
// The Devices and Seats tables shown under the Operations live runs.
import { DataTable } from "../../../layout/DataTable";
import { StatusLabel } from "../../../layout/StatusLabel";
import { deviceState, liveAge, seatText, slotsText } from "../../../features/operations/operationsWords";
import { type OperationsLive, type OpsDevice, type OpsSeat } from "../../../features/operations/operationsTypes";
import { Muted } from "./OperationsLiveCells";

export function DevicesTable({ devices, live, elapsed }: { devices: OpsDevice[]; live: OperationsLive; elapsed: number }) {
  const t = useOpsText();
  return (
    <DataTable<OpsDevice>
      label={t("Devices", "Geräte")}
      testId="ops-devices"
      rows={devices}
      rowKey={(device) => device.id}
      empty={{ text: t("No device worked here in the last 24 hours.", "In den letzten 24 Stunden war hier kein Gerät aktiv.") }}
      columns={[
        { key: "name", header: t("Device", "Gerät"), grow: true, render: (device) => (
          <span className="ops-two-lines">
            <span>{device.name}</span>
            <span className="ops-muted">{device.owner?.name ?? ""}</span>
          </span>
        ) },
        { key: "state", header: t("State", "Status"), nowrap: true, render: (device) => {
          const state = deviceState(device);
          const seen = device.online ? "" : lastSeen(liveAge(device.lastSeenAt, live.generatedAt, elapsed));
          return <StatusLabel label={liveState(state.label)} tone={state.tone} title={seen ? t(`Last seen ${seen}`, `Zuletzt gesehen: ${seen}`) : undefined} />;
        } },
        { key: "version", header: "Version", nowrap: true, render: (device) => (
          <span className="ops-inline">
            <span>{device.clientVersion || t("Unknown", "Unbekannt")}</span>
            {device.outdated ? <StatusLabel label={t("Outdated", "Veraltet")} tone="attention"
              title={device.servedVersion ? t(`Version ${device.servedVersion} is available.`, `Version ${device.servedVersion} ist verfügbar.`) : undefined} /> : null}
          </span>
        ) },
        { key: "jobs", header: t("Jobs", "Aufträge"), nowrap: true, align: "end", render: (device) => t(slotsText(device), device.maxParallelJobs ? `${device.jobsRunning} von ${device.maxParallelJobs}` : String(device.jobsRunning)) },
      ]}
    />
  );
}

export function SeatsTable({ seats }: { seats: OpsSeat[] }) {
  const t = useOpsText();
  return (
    <DataTable<OpsSeat>
      label={t("Seats", "Lizenzen")}
      testId="ops-seats"
      rows={seats}
      rowKey={(seat) => seat.user.id}
      empty={{ text: t("No seat was used here in the last 24 hours.", "In den letzten 24 Stunden wurde hier keine Lizenz genutzt.") }}
      columns={[
        { key: "user", header: "Person", grow: true, render: (seat) => seat.user.name },
        { key: "five", header: t("5 hours", "5 Stunden"), nowrap: true, align: "end", render: (seat) => {
          const value = seatText(seat.fiveHourPct);
          return value.label ? (value.tone === "neutral" ? value.label : <StatusLabel label={value.label} tone={value.tone} />) : <Muted text={t("Not known", "Unbekannt")} />;
        } },
        { key: "resets", header: t("Resets at", "Zurücksetzung"), nowrap: true, render: (seat) => clockText(seat.fiveHourResetsAt) || <Muted text={t("Not known", "Unbekannt")} /> },
        { key: "seven", header: t("7 days", "7 Tage"), nowrap: true, align: "end", render: (seat) => seatText(seat.sevenDayPct).label || <Muted text={t("Not known", "Unbekannt")} /> },
      ]}
    />
  );
}

/** "16:20" in the viewer's time zone. */
function clockText(iso: string | null): string {
  if (!iso) return "";
  const at = new Date(iso);
  return Number.isNaN(at.getTime()) ? "" : at.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}
