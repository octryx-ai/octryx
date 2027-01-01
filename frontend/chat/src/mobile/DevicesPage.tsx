// The person's Macs on the phone: online or offline, paused or needing a login, how many jobs run there
// now and the Claude Code sessions open on each. The state words are the web's (devicesModel.deviceStatus).

import { useCallback, useEffect, useState } from "react";
import { StatusLabel, type StatusTone } from "../layout/StatusLabel";
import {
  CONNECT_COMMAND,
  deviceStatus,
  osLabel,
  readDevice,
  relativeTime,
  type DeviceStatus,
  type MyDevice,
} from "../features/devices/devicesModel";
import { CopyButton } from "./CopyButton";
import { LoadProblem } from "./LoadProblem";
import { loadDevices } from "./mobileApi";
import { LiveRows } from "./ChatList";
import type { LiveSession } from "./mobileLiveSessions";
import { deviceRoutes } from "./engineSeatModel";
import { DetailHeader } from "./PageHeader";
import { useRefreshEvent } from "./pullToRefresh";

const POLL_MS = 10000;

const TONES: Record<DeviceStatus["tone"], StatusTone> = {
  running: "info",
  active: "success",
  neutral: "neutral",
  attention: "attention",
};

/** A Mac that needs the person (paused, login ended), then one that is offline, then the working ones. */
function problemsFirst(devices: MyDevice[]): MyDevice[] {
  const rank = (device: MyDevice) => (deviceStatus(device).tone === "attention" ? 0 : device.connected ? 2 : 1);
  return [...devices].sort((a, b) => rank(a) - rank(b));
}

/** What is known of a Mac, as label and value; an unknown value has no line. */
function deviceFacts(device: MyDevice): [string, string][] {
  const facts: [string, string][] = [
    ["Jobs", device.connected ? `${device.runningJobs} of ${device.maxParallelJobs} running` : ""],
    ["Last seen", device.connected ? "now" : relativeTime(device.lastSeenAt)],
    ["System", [osLabel(String(device.os)), device.clientVersion && `octryx-claude ${device.clientVersion}`].filter(Boolean).join(" · ")],
    ["Folders", device.folders.length ? `${device.folders.length} allowed` : ""],
    ["Billing", deviceRoutes(device)],
  ];
  return facts.filter(([, value]) => value);
}

function DeviceCard({ device, sessions, onOpenLive }: {
  device: MyDevice;
  sessions: LiveSession[];
  onOpenLive: (session: LiveSession) => void;
}) {
  const status = deviceStatus(device);
  return (
    <section className="m-panel m-device" aria-label={device.name}>
      <header className="m-device-head">
        <span className={`m-dot ${device.connected ? (device.runningJobs ? "m-dot-blue" : "m-dot-green") : "m-dot-idle"}`} aria-hidden="true" />
        <h2>{device.name}</h2>
        <StatusLabel label={status.label} tone={TONES[status.tone]} />
      </header>
      {device.needsLogin && !device.connected && (
        <p className="m-muted">
          Its login ended. On the Mac, run <code>octryx-claude device enable</code>.
        </p>
      )}
      <dl className="m-facts">
        {deviceFacts(device).map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {sessions.length > 0 && (
        <>
          <h3 className="m-section">Coding sessions</h3>
          <LiveRows sessions={sessions} onOpen={onOpenLive} />
        </>
      )}
    </section>
  );
}

export function DevicesPage({
  liveSessions,
  onBack,
  onOpenLive,
}: {
  liveSessions: LiveSession[];
  onBack: () => void;
  onOpenLive: (session: LiveSession) => void;
}) {
  const [devices, setDevices] = useState<MyDevice[] | null>(null);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    try {
      const raw = (await loadDevices()) as { items?: unknown[] } | null;
      setDevices(problemsFirst((raw?.items ?? []).map(readDevice).filter((item): item is MyDevice => item !== null)));
      setError("");
    } catch {
      setError("Your Macs could not be loaded.");
    }
  }, []);
  useRefreshEvent(load);
  useEffect(() => {
    void load();
    const timer = window.setInterval(() => !document.hidden && void load(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [load]);
  const online = devices?.filter((device) => device.connected).length ?? 0;
  return (
    <div className="m-screen">
      <DetailHeader
        title="Your Macs"
        subtitle={devices ? `${online} of ${devices.length} online` : undefined}
        onBack={onBack}
      />
      <main className="m-body">
        {error && <LoadProblem text={error} onRetry={load} />}
        {devices === null && !error && <p className="m-empty">Loading…</p>}
        {devices?.length === 0 && (
          <div className="m-empty">
            <p>No Mac is connected yet. On your Mac, run:</p>
            <code className="m-command">{CONNECT_COMMAND}</code>
            <CopyButton value={CONNECT_COMMAND} label="Copy command" />
            <button type="button" className="m-secondary" onClick={() => void load()}>
              Check again
            </button>
          </div>
        )}
        {devices?.map((device) => (
          <DeviceCard key={device.id} device={device} onOpenLive={onOpenLive}
            sessions={liveSessions.filter((session) => session.deviceId === device.id)} />
        ))}
      </main>
    </div>
  );
}
