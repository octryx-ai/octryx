import { useState } from "react";

import { SettingsDrawer } from "../../features/projectsTab/SettingsDrawer";
import { revokeDevice, updateDevice } from "../../features/devices/devicesApi";
import { osLabel, readDevice } from "../../features/devices/devicesModel";
import type { MyDevice } from "../../features/devices/devicesModel";
import { text, useLocale } from "../../i18n/index";
import { deviceProblemText, deviceServiceText, deviceTimeText, type DeviceProblem } from "./devicesText";

type DeviceDrawerProps = {
  device: MyDevice;
  onClose: () => void;
  onChanged: (device: MyDevice) => void;
  onRevoked: (deviceId: string) => void;
};

function useDeviceEdits({ device, onChanged, onRevoked }: Omit<DeviceDrawerProps, "onClose">) {
  const [problem, setProblem] = useState<DeviceProblem | null>(null);
  const [renaming, setRenaming] = useState(false);
  const [busy, setBusy] = useState(false);

  const patch = async (change: { name?: string; folders?: string[] }) => {
    setBusy(true);
    try {
      const next = readDevice(await updateDevice(device.id, change));
      if (next) onChanged(next);
      setProblem(null);
      setRenaming(false);
    } catch (error) {
      setProblem({ error });
    } finally {
      setBusy(false);
    }
  };

  const revoke = async () => {
    setBusy(true);
    try {
      await revokeDevice(device.id);
      onRevoked(device.id);
    } catch (error) {
      setProblem({ error });
      setBusy(false);
    }
  };

  return { problem, renaming, setRenaming, busy, patch, revoke };
}

// One device of the owner: its facts, its folder allowlist (the platform can only remove folders; adding
// happens on the device), rename and revoke.
export function DeviceDrawer({ device, onClose, onChanged, onRevoked }: DeviceDrawerProps) {
  const locale = useLocale();
  const { problem, renaming, setRenaming, busy, patch, revoke } = useDeviceEdits({ device, onChanged, onRevoked });

  return (
    <SettingsDrawer eyebrow={text(locale, "My device", "Mein Gerät")} title={device.name} size="detail" onClose={onClose}
      footer={<RevokeActions busy={busy} onRevoke={() => void revoke()} />}>
      {problem ? <p className="work-area__error" role="alert">{deviceProblemText(locale, problem)}</p> : null}
      <section className="work-detail__section">
        <h3>{text(locale, "Device", "Gerät")}</h3>
        <dl className="work-detail__kv">
          <dt>Name</dt>
          <dd>
            <DeviceName current={device.name} renaming={renaming} busy={busy} onRenaming={setRenaming}
              onSave={(name) => void patch({ name })} />
          </dd>
          <DeviceFacts device={device} />
        </dl>
      </section>
      <AllowedFolders folders={device.folders} busy={busy}
        onRemove={(folder) => void patch({ folders: device.folders.filter((item) => item !== folder) })} />
    </SettingsDrawer>
  );
}

function RevokeActions({ busy, onRevoke }: { busy: boolean; onRevoke: () => void }) {
  const locale = useLocale();
  const [confirmRevoke, setConfirmRevoke] = useState(false);
  return (
    <>
      {confirmRevoke ? (
        <>
          <span className="device-muted">
            {text(locale, "The device token ends at once and running jobs stop.",
              "Das Geräte-Token endet sofort und laufende Aufträge werden gestoppt.")}
          </span>
          <button type="button" className="admin-panel__action-btn" onClick={() => setConfirmRevoke(false)} disabled={busy}>
            {text(locale, "Cancel", "Abbrechen")}
          </button>
          <button type="button" className="admin-panel__action-btn admin-panel__action-btn--danger" onClick={onRevoke}
            disabled={busy}>
            {text(locale, "Revoke now", "Jetzt widerrufen")}
          </button>
        </>
      ) : (
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--danger"
          onClick={() => setConfirmRevoke(true)}>
          {text(locale, "Revoke device", "Gerätezugriff widerrufen")}
        </button>
      )}
    </>
  );
}

function DeviceName({ current, renaming, busy, onRenaming, onSave }: {
  current: string;
  renaming: boolean;
  busy: boolean;
  onRenaming: (renaming: boolean) => void;
  onSave: (name: string) => void;
}) {
  const locale = useLocale();
  const [name, setName] = useState(current);
  if (!renaming) {
    return (
      <span className="device-row">
        {current}
        <button type="button" className="admin-panel__action-btn" onClick={() => onRenaming(true)}>
          {text(locale, "Rename", "Umbenennen")}
        </button>
      </span>
    );
  }
  return (
    <form className="device-rename" onSubmit={(event) => { event.preventDefault(); onSave(name); }}>
      <input className="admin-panel__input" aria-label={text(locale, "Device name", "Gerätename")} value={name} maxLength={80}
        onChange={(event) => setName(event.target.value)} autoFocus />
      <button type="submit" className="admin-panel__action-btn" disabled={busy || !name.trim()}>
        {text(locale, "Save", "Speichern")}
      </button>
      <button type="button" className="admin-panel__action-btn" onClick={() => { onRenaming(false); setName(current); }}>
        {text(locale, "Cancel", "Abbrechen")}
      </button>
    </form>
  );
}

function DeviceFacts({ device }: { device: MyDevice }) {
  const locale = useLocale();
  const lastSeen = deviceTimeText(locale, device.lastSeenAt);
  return (
    <>
      <dt>{text(locale, "Id", "ID")}</dt>
      <dd className="device-mono">{device.id}</dd>
      <dt>System</dt>
      <dd>{osLabel(device.os)} · {deviceServiceText(locale, device.serviceKind)}</dd>
      <dt>Version</dt>
      <dd>{device.clientVersion ? `octryx-claude ${device.clientVersion}` : text(locale, "unknown", "unbekannt")}</dd>
      <dt>{text(locale, "Connection", "Verbindung")}</dt>
      <dd>
        {device.connected
          ? text(locale, "connected · outbound WebSocket", "verbunden · ausgehender WebSocket")
          : text(locale, `offline · last seen ${lastSeen}`, `offline · zuletzt gesehen: ${lastSeen}`)}
      </dd>
      <dt>{text(locale, "Parallel jobs", "Parallele Aufträge")}</dt>
      <dd>
        {text(locale, `${device.runningJobs} running · limit ${device.maxParallelJobs}`,
          `${device.runningJobs} laufend · Limit ${device.maxParallelJobs}`)}
      </dd>
      <dt>{text(locale, "Credential", "Zugangsdaten")}</dt>
      <dd>
        {text(locale, "device token, short-lived and refreshed by the device; revoking ends it at once",
          "Geräte-Token, kurzlebig und vom Gerät erneuert; ein Widerruf beendet es sofort")}
      </dd>
    </>
  );
}

function AllowedFolders({ folders, busy, onRemove }: { folders: string[]; busy: boolean; onRemove: (folder: string) => void }) {
  const locale = useLocale();
  return (
    <section className="work-detail__section">
      <h3>{text(locale, "Allowed folders", "Erlaubte Ordner")}</h3>
      <p className="device-muted">
        {text(locale,
          "Jobs can only start in these folders (and their subfolders). Removing here narrows the list at once; adding is only possible on the device (",
          "Aufträge können nur in diesen Ordnern (und ihren Unterordnern) starten. Entfernen schränkt die Liste sofort ein; hinzufügen lassen sich Ordner nur auf dem Gerät (")}
        <span className="device-mono">octryx-claude device folders add</span>
        {text(locale, "), so a stolen platform login cannot widen it.",
          "), damit eine gestohlene Plattformanmeldung sie nicht erweitern kann.")}
      </p>
      <div>
        {folders.length === 0 ? (
          <p className="device-muted">{text(locale, "No folder is allowed.", "Kein Ordner ist erlaubt.")}</p>
        ) : null}
        {folders.map((folder) => (
          <div key={folder} className="device-folder">
            <span>{folder}</span>
            <button type="button" className="admin-users__row-btn" title={text(locale, "Remove", "Entfernen")}
              aria-label={text(locale, `Remove ${folder}`, `${folder} entfernen`)} disabled={busy} onClick={() => onRemove(folder)}>
              ✕
            </button>
          </div>
        ))}
      </div>
    </section>
  );
}
