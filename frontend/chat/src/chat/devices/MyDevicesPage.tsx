import { useCallback, useEffect, useState } from "react";

import { loadMyDevices, pauseAllDevices } from "../../features/devices/devicesApi";
import { CONNECT_COMMAND, deviceStatus, osLabel, readMyDevices } from "../../features/devices/devicesModel";
import type { MyDevice, MyDevices } from "../../features/devices/devicesModel";
import { text, useLocale } from "../../i18n/index";
import { PageHeader } from "../../layout/PageHeader";
import { DeviceDrawer } from "./DeviceDrawer";
import { deviceProblemText, deviceServiceText, deviceStatusText, deviceTimeText, type DeviceProblem } from "./devicesText";
import { MyPhonesSection } from "./MyPhonesSection";

// My settings → Devices: the caller's own octryx-claude devices, the connect command, "Pause all my
// devices" (personal kill switch) and a drawer per device (folders, rename, revoke).
export function MyDevicesPage({ pollMs = 15000 }: { pollMs?: number }) {
  const locale = useLocale();
  const { devices, problem, openId, setOpenId, copied, togglePauseAll, copy, replace } = useMyDevices(pollMs);
  const open = devices?.items.find((item) => item.id === openId) ?? null;
  const allPaused = devices?.allPaused ?? false;

  return (
    <>
      <div className="admin-panel__header">
        <PageHeader eyebrow={text(locale, "My settings", "Meine Einstellungen")} title={text(locale, "Devices", "Geräte")}
          purpose={text(locale, "The computers and phones that run work for you.",
            "Die Computer und Telefone, die für Sie arbeiten.")}
          secondary={<PauseAllSwitch allPaused={allPaused} disabled={!devices?.items.length} onToggle={() => void togglePauseAll()} />} />
      </div>
      <div className="admin-panel__body">
        <div className="admin-panel__stack">
          {problem ? <p className="work-area__error" role="alert">{deviceProblemText(locale, problem)}</p> : null}
          {allPaused ? (
            <div className="device-warn" role="status">
              {text(locale,
                "All your devices are paused: running jobs were stopped and new requests can only run on the Server.",
                "Alle Ihre Geräte sind pausiert: Laufende Aufträge wurden gestoppt, neue Anfragen können nur auf dem Server laufen.")}
            </div>
          ) : null}
          <ConnectDeviceCard copied={copied} onCopy={() => void copy()} />
          {devices === null && !problem ? (
            <p className="device-muted" role="status">{text(locale, "Loading your devices…", "Ihre Geräte werden geladen…")}</p>
          ) : null}
          {devices && devices.items.length === 0 ? (
            <p className="admin-panel__hint">{text(locale, "No device is connected yet.", "Noch kein Gerät ist verbunden.")}</p>
          ) : null}
          {devices && devices.items.length > 0 ? (
            <DeviceTable devices={devices} onOpen={setOpenId} />
          ) : null}
          <MyPhonesSection />
          <p className="admin-panel__hint">
            {text(locale,
              "Devices belong to you only. Admins see that a device exists, its status and its audit trail, and can revoke it — they can never send it work or answer its approvals.",
              "Geräte gehören nur Ihnen. Admins sehen, dass ein Gerät existiert, seinen Status und sein Audit-Protokoll, und können seinen Zugriff widerrufen – sie können ihm nie Arbeit senden oder seine Freigaben beantworten.")}
          </p>
        </div>
      </div>
      {open ? (
        <DeviceDrawer
          device={open}
          onClose={() => setOpenId(null)}
          onChanged={(next) => replace(next)}
          onRevoked={(id) => {
            setOpenId(null);
            replace(null, id);
          }}
        />
      ) : null}
    </>
  );
}

// The caller's devices, polled while the page is visible, with pause all, copy command and a changed or removed device.
function useMyDevices(pollMs: number) {
  const [devices, setDevices] = useState<MyDevices | null>(null);
  const [problem, setProblem] = useState<DeviceProblem | null>(null);
  const [openId, setOpenId] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const load = useCallback(async () => {
    try {
      const listed = readMyDevices(await loadMyDevices());
      setDevices(listed);
      setProblem(listed ? null : "unreadable");
    } catch {
      setProblem("unavailable");
    }
  }, []);

  useEffect(() => {
    void load();
    const timer = setInterval(() => {
      if (document.visibilityState !== "hidden") void load();
    }, pollMs);
    return () => clearInterval(timer);
  }, [load, pollMs]);

  const togglePauseAll = async () => {
    if (!devices) return;
    try {
      setDevices(readMyDevices(await pauseAllDevices(!devices.allPaused)) ?? devices);
      setProblem(null);
    } catch (error) {
      setProblem({ error });
    }
  };

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(CONNECT_COMMAND);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  const replace = (next: MyDevice | null, removedId?: string) => {
    setDevices((current) => {
      if (!current) return current;
      const items = current.items
        .filter((item) => item.id !== removedId)
        .map((item) => (next && item.id === next.id ? next : item));
      return { items, allPaused: items.length > 0 && items.every((item) => item.paused) };
    });
  };
  return { devices, problem, openId, setOpenId, copied, togglePauseAll, copy, replace };
}

function PauseAllSwitch({ allPaused, disabled, onToggle }: { allPaused: boolean; disabled: boolean; onToggle: () => void }) {
  const locale = useLocale();
  const label = text(locale, "Pause all my devices", "Alle meine Geräte pausieren");
  return (
    <div className="device-row">
      <span className="device-muted">{label}</span>
      <span
        className={`toggle-switch ${allPaused ? "toggle-switch--on" : ""}`}
        role="switch"
        aria-checked={allPaused}
        aria-label={label}
        aria-disabled={disabled}
        title={text(locale, "Personal kill switch: devices reject new jobs and stop running ones",
          "Persönlicher Notschalter: Geräte lehnen neue Aufträge ab und stoppen laufende")}
        tabIndex={0}
        onClick={onToggle}
        onKeyDown={(event) => {
          if (event.key === " " || event.key === "Enter") {
            event.preventDefault();
            onToggle();
          }
        }}
      />
    </div>
  );
}

function ConnectDeviceCard({ copied, onCopy }: { copied: boolean; onCopy: () => void }) {
  const locale = useLocale();
  return (
    <section className="admin-panel__card">
      <div className="admin-panel__section-header"><span>{text(locale, "Connect a device", "Gerät verbinden")}</span></div>
      <p className="admin-panel__hint">
        {text(locale,
          "On the device, after installing octryx-claude (Agents → Install), run this once. It registers the device to you, installs the background service and connects outbound — no inbound port is opened.",
          "Führen Sie dies einmal auf dem Gerät aus, nachdem Sie octryx-claude installiert haben (Agenten → Installieren). Es registriert das Gerät auf Sie, installiert den Hintergrunddienst und verbindet sich ausgehend – es wird kein eingehender Port geöffnet.")}
      </p>
      <div className="device-cmd">
        <code>{CONNECT_COMMAND}</code>
        <button type="button" className="admin-panel__action-btn" onClick={onCopy}>
          {copied ? text(locale, "Copied", "Kopiert") : text(locale, "Copy", "Kopieren")}
        </button>
      </div>
    </section>
  );
}

function DeviceTable({ devices, onOpen }: { devices: MyDevices; onOpen: (id: string) => void }) {
  const locale = useLocale();
  const headers = {
    device: text(locale, "Device", "Gerät"),
    status: "Status",
    service: text(locale, "Service", "Dienst"),
    profiles: text(locale, "Profiles", "Profile"),
    folders: text(locale, "Folders", "Ordner"),
    seen: text(locale, "Last seen", "Zuletzt gesehen"),
  };
  return (
    <table className="admin-panel__table device-cards">
      <thead>
        <tr>{Object.entries(headers).map(([key, header]) => <th key={key}>{header}</th>)}<th scope="col"><span className="ds-visually-hidden">{text(locale, "Actions", "Aktionen")}</span></th></tr>
      </thead>
      <tbody>
        {devices.items.map((device) => {
          const status = deviceStatus(device);
          return (
            <tr key={device.id} className={status.offline ? "admin-panel__row--inactive" : undefined}>
              <td data-label={headers.device}>
                <div className="device-name">{device.name}</div>
                <div className="device-muted">{osLabel(device.os)} · {device.id}</div>
              </td>
              <td data-label={headers.status}>
                <span className={`work-badge work-badge--${status.tone}`}>{deviceStatusText(locale, device)}</span>
              </td>
              <td data-label={headers.service} className="admin-panel__cell--muted">
                {deviceServiceText(locale, device.serviceKind)}{device.clientVersion ? ` · ${device.clientVersion}` : ""}
              </td>
              <td data-label={headers.profiles}>{device.profiles.join(", ") || "—"}</td>
              <td data-label={headers.folders}>{device.folders.length}</td>
              <td data-label={headers.seen} className="admin-panel__cell--muted">
                {device.connected ? text(locale, "now", "jetzt") : deviceTimeText(locale, device.lastSeenAt)}
              </td>
              <td data-label="">
                <button type="button" className="admin-panel__action-btn" onClick={() => onOpen(device.id)}>
                  Details
                </button>
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
