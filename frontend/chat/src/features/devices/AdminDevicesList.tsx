import { useCallback, useEffect, useState } from "react";

import { text as t, useLocale, type Locale } from "../../i18n/index";
import { useConfirmAction, type ConfirmRequest } from "../confirm/useConfirmAction";
import { ActionMenu } from "../workflowSurfaces/ActionMenu";
import { DataTable, type DataTableColumn } from "../../layout/DataTable";
import { EmptyLine } from "../../layout/EmptyLine";
import { SidePanel } from "../../layout/SidePanel";
import { StatusLabel } from "../../layout/StatusLabel";
import {
  adminDeviceState, filterDevices, isRevocable, readAdminDevices, sortDevices, type AdminDevice, type DeviceStateFilter,
} from "./adminDevicesModel";
import { adminRevokeDevice, loadAdminDevices } from "./devicesApi";
import { deviceFacts, lastSeenLabel, runningJobsWarning } from "./adminDevicesText";
import { CONNECT_COMMAND, osLabel } from "./devicesModel";
import { DeviceLoginValidity } from "./DeviceLoginValidity";
import "./devices.css";

// Admin › Platform › Devices (platform admins): every user's devices as a full-width table, without
// their folders; a row opens its facts in the side panel. An admin can revoke a device with a reason, never
// send it work or answer its approvals. Revoke sits in the row's ⋯ menu and the panel footer, confirmed in the app.

function DeviceFacts({ device }: { device: AdminDevice }) {
  const locale = useLocale();
  return (
    <dl className="platform-facts" data-testid="admin-device-facts">
      {deviceFacts(locale, device).map(([label, value]) => (
        <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
      ))}
    </dl>
  );
}

function DevicesToolbar({ query, state, onQuery, onState }: {
  query: string;
  state: DeviceStateFilter;
  onQuery: (value: string) => void;
  onState: (value: DeviceStateFilter) => void;
}) {
  const locale = useLocale();
  return (
    <div className="admin-users__toolbar">
      <input className="admin-users__toolbar-input" value={query} onChange={(event) => onQuery(event.target.value)}
        placeholder={t(locale, "Search devices or people...", "Geräte oder Personen suchen…")}
        aria-label={t(locale, "Search devices or people", "Geräte oder Personen suchen")} />
      <select className="admin-users__toolbar-select" value={state} onChange={(event) => onState(event.target.value as DeviceStateFilter)}
        aria-label={t(locale, "Filter device state", "Gerätestatus filtern")}>
        <option value="all">{t(locale, "All states", "Alle Status")}</option>
        <option value="connected">{t(locale, "Connected", "Verbunden")}</option>
        <option value="offline">{t(locale, "Offline", "Offline")}</option>
        <option value="paused">{t(locale, "Paused", "Pausiert")}</option>
        <option value="revoked">{t(locale, "Revoked", "Widerrufen")}</option>
      </select>
    </div>
  );
}

const deviceColumns = (locale: Locale): DataTableColumn<AdminDevice>[] => [
  { key: "device", header: t(locale, "Device", "Gerät"), grow: true, render: (device) => device.name },
  { key: "owner", header: t(locale, "Owner", "Besitzer"), render: (device) => device.ownerName },
  { key: "system", header: "System", nowrap: true, render: (device) => osLabel(device.os) },
  { key: "client", header: "Client", nowrap: true, render: (device) => device.clientVersion ?? "—" },
  { key: "state", header: t(locale, "State", "Status"), nowrap: true, render: (device) => {
    const { label, tone } = adminDeviceState(device, locale);
    return <StatusLabel label={label} tone={tone} />;
  } },
  { key: "seen", header: t(locale, "Last seen", "Zuletzt gesehen"), nowrap: true, render: (device) => lastSeenLabel(locale, device) },
];

function DevicePanel({ device, onClose, onRevoke }: { device: AdminDevice; onClose: () => void; onRevoke: () => void }) {
  const locale = useLocale();
  return (
    <SidePanel
      title={device.name}
      subtitle={`${device.ownerName} · ${osLabel(device.os)}`}
      onClose={onClose}
      testId="admin-device-panel"
      footer={isRevocable(device) ? (
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--danger"
          onClick={onRevoke}>{t(locale, "Revoke…", "Widerrufen…")}</button>
      ) : null}
    >
      <DeviceFacts device={device} />
    </SidePanel>
  );
}

function revokeRequest(locale: Locale, device: AdminDevice, revoke: (reason: string) => Promise<void>): ConfirmRequest {
  return {
    title: t(locale, `Revoke device ${device.name}?`, `Gerät ${device.name} widerrufen?`),
    body: (
      <p>
        {t(locale, `${device.ownerName} can no longer send work to it; it has to be connected again.`,
          `${device.ownerName} kann keine Arbeit mehr an das Gerät senden; es muss neu verbunden werden.`)}
        {runningJobsWarning(locale, device.runningJobs)}
      </p>
    ),
    field: { label: t(locale, "Reason for revoking", "Grund für den Widerruf"),
      placeholder: t(locale, "e.g. Laptop replaced", "z. B. Laptop ersetzt"), required: true },
    confirmLabel: t(locale, `Revoke ${device.name}`, `${device.name} widerrufen`),
    done: t(locale, `Device ${device.name} revoked.`, `Gerät ${device.name} widerrufen.`),
    run: revoke,
  };
}

function useAdminDevices(locale: Locale) {
  const [devices, setDevices] = useState<AdminDevice[] | null>(null);
  const [problem, setProblem] = useState(false);

  const load = useCallback(async () => {
    try {
      setDevices(readAdminDevices(await loadAdminDevices()));
      setProblem(false);
    } catch {
      // Rows already read stay: a failed reload is not an empty platform.
      setProblem(true);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const revoke = async (device: AdminDevice, reason: string) => {
    try {
      await adminRevokeDevice(device.id, reason);
    } catch {
      throw new Error(t(locale, "The device could not be revoked.", "Das Gerät konnte nicht widerrufen werden."));
    }
    // The server confirmed it, so the row says Revoked even when the reload fails.
    setDevices((current) => current?.map((item) => (item.id === device.id ? { ...item, status: "revoked", connected: false } : item)) ?? null);
    await load();
  };
  return { devices, problem, load, revoke };
}

export function AdminDevicesList() {
  const locale = useLocale();
  const { devices, problem, load, revoke } = useAdminDevices(locale);
  const [openId, setOpenId] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [state, setState] = useState<DeviceStateFilter>("all");
  const { ask, dialog, notice } = useConfirmAction();
  const askRevoke = (device: AdminDevice) => ask(revokeRequest(locale, device, (reason) => revoke(device, reason)));

  const open = devices?.find((device) => device.id === openId) ?? null;
  const shown = sortDevices(filterDevices(devices ?? [], query, state));
  const clearFilters = () => {
    setQuery("");
    setState("all");
  };

  return (
    <section className="platform-page" aria-label={t(locale, "Devices", "Geräte")} data-testid="admin-devices">
      <DeviceLoginValidity />
      {notice}
      {problem ? (
        <EmptyLine text={t(locale, "The devices could not be loaded.", "Die Geräte konnten nicht geladen werden.")}
          action={{ label: t(locale, "Try again", "Erneut versuchen"), onClick: () => void load() }} testId="admin-devices-error" />
      ) : null}
      {devices?.length ? <DevicesToolbar query={query} state={state} onQuery={setQuery} onState={setState} /> : null}
      {devices === null && problem ? null : (
        <DataTable<AdminDevice>
          label={t(locale, "Devices", "Geräte")}
          testId="admin-devices-table"
          loading={devices === null}
          rows={shown}
          rowKey={(device) => device.id}
          selectedKey={openId}
          onOpen={(device) => setOpenId(device.id)}
          empty={devices?.length
            ? { text: t(locale, "No devices match these filters.", "Kein Gerät entspricht diesen Filtern."),
              action: { label: t(locale, "Clear filters", "Filter zurücksetzen"), onClick: clearFilters } }
            : { text: t(locale,
              `No device is connected yet. People connect their own: run ${CONNECT_COMMAND} on the device. The command is also under My settings › Devices.`,
              `Noch kein Gerät verbunden. Personen verbinden ihr Gerät selbst: auf dem Gerät ${CONNECT_COMMAND} ausführen. Der Befehl steht auch unter Meine Einstellungen › Geräte.`) }}
          columns={deviceColumns(locale)}
          rowMenu={(device) => (isRevocable(device) ? (
            <ActionMenu row={{ objectName: device.name }}
              items={[{ label: t(locale, "Revoke…", "Widerrufen…"), danger: true, onSelect: () => askRevoke(device) }]} />
          ) : null)}
        />
      )}
      {open ? <DevicePanel device={open} onClose={() => setOpenId(null)} onRevoke={() => askRevoke(open)} /> : null}
      {dialog}
    </section>
  );
}
