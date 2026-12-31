import { useCallback, useEffect, useRef, useState } from "react";

import { deviceAccess, type DeviceAccess, type DeviceList } from "./deviceAccess";
import { DeviceModelPill } from "./DeviceModelPill";
import { loadDeviceRunsPolicy, loadMyDevices } from "../../features/devices/devicesApi";
import { deviceRunsBlocked, readDeviceRunsPolicy, workspaceAllowsSeat, type DeviceRunsPolicy } from "../../features/devices/deviceRunsPolicyModel";
import { deviceStatus, readMyDevices, type MyDevice } from "../../features/devices/devicesModel";
import {
  SERVER_TARGET,
  runOnLabel,
  runsOnOwnDevice,
  setExecutionTarget,
  useExecutionTarget,
  type DeviceProfile,
} from "../../features/devices/executionTarget";
import { useLocale } from "../../i18n/index";
import { deviceLineText, runOnCopy } from "./runOnText";
import "../../features/devices/devices.css";

// The composer's "Run on" control: Server or one of the caller's own devices, and for a
// device its folder (from the device's allowlist) and profile (governed, or seat when the device has a seat
// login), and the model (`DeviceModelPill`). Offline or paused devices are listed but cannot be picked.
function ServerIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="device-pill-icon">
      <rect x="4" y="4" width="16" height="6" rx="1.5" /><rect x="4" y="14" width="16" height="6" rx="1.5" />
      <path d="M8 7h.01M8 17h.01" />
    </svg>
  );
}

function LaptopIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="device-pill-icon">
      <rect x="4" y="5" width="16" height="10" rx="1.5" /><path d="M2 19h20" />
    </svg>
  );
}

const seatAvailable = (device: MyDevice | undefined) => !!device && device.profiles.includes("seat") && device.seatLogin;

// The caller's devices (read again when the list opens), the Workspace's device-run policy and the open list that
// closes on an outside click or Escape.
function useRunOnControl(projectId: string, targetDeviceId: string) {
  const [list, setList] = useState<DeviceList>({ state: "loading", items: [], readFor: targetDeviceId });
  const [policy, setPolicy] = useState<DeviceRunsPolicy | null>(null);
  const [open, setOpen] = useState(false);
  const shellRef = useRef<HTMLDivElement | null>(null);
  const latestRead = useRef(0);

  // Read again for another saved device: it may have been connected after the last read.
  const load = useCallback(async () => {
    latestRead.current += 1;
    const read = latestRead.current;
    let items: MyDevice[] | null = null;
    try {
      items = readMyDevices(await loadMyDevices())?.items ?? null;
    } catch {
      items = null;
    }
    // Reads overlap; a slow older answer must not replace a newer one.
    if (read !== latestRead.current) return;
    // A failed read is not an empty list: it must not make a saved device look removed.
    setList(items ? { state: "ready", items, readFor: targetDeviceId } : { state: "failed", items: [], readFor: targetDeviceId });
  }, [targetDeviceId]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!projectId) {
      setPolicy(null);
      return;
    }
    let current = true;
    loadDeviceRunsPolicy(projectId)
      .then((raw) => { if (current) setPolicy(readDeviceRunsPolicy(raw)); })
      .catch(() => { if (current) setPolicy(null); });
    return () => { current = false; };
  }, [projectId, open]);

  useEffect(() => {
    if (!open) return undefined;
    void load();
    const close = (event: MouseEvent) => {
      if (shellRef.current && !shellRef.current.contains(event.target as Node)) setOpen(false);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", escape);
    };
  }, [open, load]);

  return { list, policy, open, setOpen, shellRef };
}

type ExecutionTarget = ReturnType<typeof useExecutionTarget>;
type DeviceTarget = Extract<ExecutionTarget, { kind: "device" }>;

function RunOnPopover({ sessionId, target, list, blocked, setOpen, pickDevice }: {
  sessionId: string | null | undefined;
  target: ExecutionTarget;
  list: DeviceList;
  blocked: string | null;
  setOpen: (open: boolean) => void;
  pickDevice: (device: MyDevice) => void;
}) {
  const locale = useLocale();
  const copy = runOnCopy(locale);
  return (
    <div className="device-popover" role="listbox" aria-label={copy.where}>
      <div className="device-pop-label">{copy.platform}</div>
      <button type="button" role="option" aria-selected={target.kind === "server"}
        className={`device-opt ${target.kind === "server" ? "is-selected" : ""}`}
        onClick={() => { setExecutionTarget(sessionId, SERVER_TARGET); setOpen(false); }}>
        <ServerIcon />
        <span><b>Server</b><small>{copy.serverHint}</small></span>
        <span />
      </button>
      <div className="device-pop-label">{copy.myDevices}</div>
      {blocked ? <div className="device-pop-note">{blocked}</div> : null}
      {list.state === "failed" ? (
        <div className="device-pop-note">{copy.loadFailed}</div>
      ) : null}
      {list.state === "ready" && list.items.length === 0 ? <div className="device-pop-note">{copy.noDevice}</div> : null}
      {list.items.map((device) => {
        const status = deviceStatus(device);
        const unavailable = status.offline || device.paused || blocked !== null;
        return (
          <button key={device.id} type="button" role="option" disabled={unavailable}
            aria-selected={target.kind === "device" && target.deviceId === device.id}
            className={`device-opt ${target.kind === "device" && target.deviceId === device.id ? "is-selected" : ""}`}
            onClick={() => pickDevice(device)}>
            <LaptopIcon />
            <span><b>{device.name}</b><small>{deviceLineText(locale, device)}</small></span>
            <span className={`device-dot ${unavailable ? "device-dot--off" : device.runningJobs > 0 ? "device-dot--busy" : "device-dot--on"}`} />
          </button>
        );
      })}
      <div className="device-pop-foot">
        <span>{copy.onlyOwn}</span>
        <button type="button" onClick={() => { window.location.href = "/chat?area=personal"; }}>{copy.manage}</button>
      </div>
    </div>
  );
}

function DeviceTargetFields({ sessionId, projectId, target, selected, access, policy, composerDisabled, onSwitch }: {
  sessionId: string | null | undefined;
  projectId: string;
  target: DeviceTarget;
  selected: MyDevice | undefined;
  access: DeviceAccess;
  policy: DeviceRunsPolicy | null;
  composerDisabled: boolean;
  onSwitch: () => void;
}) {
  const copy = runOnCopy(useLocale());
  // A pool model is never checked against the rows (`DeviceModelPill`), so one kept from another profile would be
  // refused when the message is sent.
  const pickProfile = (profile: DeviceProfile) => setExecutionTarget(sessionId,
    { ...target, profile, ...(access === "pool" ? { model: "", modelChosen: false } : {}) });
  return (
    <>
      <label className="composer-pill" title={copy.folderTitle}>
        <span className="composer-pill__display">
          <svg viewBox="0 0 24 24" aria-hidden="true" className="device-pill-icon"><path d="M3 7h6l2 2h10v10H3z" /></svg>
          <span>{target.folder || copy.noFolder}</span>
        </span>
        <select aria-label={copy.folder} value={target.folder} disabled={composerDisabled || !selected}
          onChange={(event) => setExecutionTarget(sessionId, { ...target, folder: event.target.value })}>
          {(selected?.folders ?? (target.folder ? [target.folder] : [])).map((folder) => (
            <option key={folder} value={folder}>{folder}</option>
          ))}
        </select>
      </label>
      <label className="composer-pill" title={copy.profileTitle}>
        <span className="composer-pill__display">
          <svg viewBox="0 0 24 24" aria-hidden="true" className="device-pill-icon">
            <path d="M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6z" />
          </svg>
          <span>{copy.profile}: {target.profile}</span>
        </span>
        <select aria-label={copy.profile} value={target.profile} disabled={composerDisabled}
          onChange={(event) => pickProfile(event.target.value as DeviceProfile)}>
          <option value="governed">{`${copy.profile}: governed`}</option>
          {(seatAvailable(selected) && workspaceAllowsSeat(policy)) || target.profile === "seat" ? (
            <option value="seat">{copy.seatProfile}</option>
          ) : null}
        </select>
      </label>
      <DeviceModelPill sessionId={sessionId} projectId={projectId} target={target} disabled={composerDisabled}
        access={access} onSwitch={onSwitch} />
    </>
  );
}

export function RunOnControls({ sessionId, projectId, workspaceName, composerDisabled }: {
  sessionId: string | null | undefined;
  projectId: string;
  workspaceName: string;
  composerDisabled: boolean;
}) {
  const locale = useLocale();
  const copy = runOnCopy(locale);
  const target = useExecutionTarget(sessionId);
  const { list, policy, open, setOpen, shellRef } = useRunOnControl(projectId, target.kind === "device" ? target.deviceId : "");

  const selected = target.kind === "device" ? list.items.find((device) => device.id === target.deviceId) : undefined;
  const access = deviceAccess(target, list);
  const blocked = deviceRunsBlocked(policy, workspaceName, locale);
  const ownDevice = runsOnOwnDevice(target);
  const label = runOnLabel(target, access === "unlisted" ? copy.unlisted : selected?.name, locale);

  const pickDevice = (device: MyDevice) => {
    const folder = target.kind === "device" && device.folders.includes(target.folder) ? target.folder : device.folders[0] ?? "";
    setExecutionTarget(sessionId, { kind: "device", deviceId: device.id, folder, profile: "governed", model: "" });
    setOpen(false);
  };

  return (
    <div className="device-target" ref={shellRef}>
      {open ? (
        <RunOnPopover sessionId={sessionId} target={target} list={list} blocked={blocked} setOpen={setOpen}
          pickDevice={pickDevice} />
      ) : null}
      <button type="button" className={`composer-pill ${ownDevice ? "composer-pill--active" : ""}`}
        title={copy.where} aria-haspopup="listbox" aria-expanded={open} disabled={composerDisabled}
        onClick={() => setOpen((current) => !current)}>
        <span className="composer-pill__display">
          {ownDevice ? <LaptopIcon /> : <ServerIcon />}
          <span>{label}</span>
        </span>
      </button>
      {target.kind === "device" ? (
        <DeviceTargetFields sessionId={sessionId} projectId={projectId} target={target} selected={selected}
          access={access} policy={policy} composerDisabled={composerDisabled} onSwitch={() => setOpen(true)} />
      ) : null}
    </div>
  );
}
