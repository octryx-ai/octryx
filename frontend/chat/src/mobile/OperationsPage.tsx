// Operations on the phone: the desktop's Operations › Live as cards,
// the most urgent first. Each card says its state, one line of where or what, and its main action (answer or open
// the run; Abort sits in the run's own "Steer the run"). Devices and seats follow. Not the "Live" page of a Mac's
// Claude Code session (LivePage.tsx): this one is about the platform's runs.

import type { ReactNode } from "react";
import { formatLocaleClock, localTimeZone, text, useLocale, type Locale } from "../i18n/index";
import { StatusLabel } from "../layout/StatusLabel";
import { opsErrorText } from "../features/operations/operationsText";
import { agoText, countTiles, deviceState, liveAge, runMeta, runStateLabel, seatText, slotsText } from "../features/operations/operationsWords";
import { cardLine, runMainAction } from "../features/operations/operationsActions";
import type { OpsCounts, OpsDevice, OpsRun, OpsSeat } from "../features/operations/operationsTypes";
import { updatedText, useOperationsLive } from "../features/operations/useOperationsLive";
import { LoadProblem } from "./LoadProblem";
import { startSession } from "./mobileSession";
import { DetailHeader } from "./PageHeader";
import { useRefreshEvent } from "./pullToRefresh";

const OPTIONS = { renew: startSession };
// The answer when no Workspace is chosen (operationsApi): choosing one helps, trying again does not.
const CHOOSE_WORKSPACE = "Choose a Workspace to see what runs in it.";

export function OperationsPage({
  workspace,
  switcher,
  onBack,
  onOpenRun,
}: {
  workspace: string;
  // Who is not an administrator sees one Workspace's runs, so it can be chosen here.
  switcher?: ReactNode;
  onBack: () => void;
  onOpenRun: (runId: string, title: string) => void;
}) {
  const locale = useLocale();
  const { live, error, loadedAt, now, reload } = useOperationsLive(workspace, OPTIONS);
  useRefreshEvent(reload);
  const elapsed = loadedAt === null ? 0 : (now - loadedAt) / 1000;
  return (
    <div className="m-screen">
      <DetailHeader title={text(locale, "Operations", "Betrieb")} subtitle={updatedText(loadedAt, now, locale) || undefined} onBack={onBack} />
      <main className="m-body" data-testid="m-operations">
        {switcher}
        {error && <LoadProblem text={opsErrorText(locale, error)} onRetry={error === CHOOSE_WORKSPACE ? undefined : reload} />}
        {live === null && !error && <p className="m-empty">{text(locale, "Loading…", "Wird geladen…")}</p>}
        {live && <CountTiles counts={live.counts} />}
        {live && live.runs.length === 0 && (
          <div className="m-empty">
            <p>{text(locale, "No run is active right now.", "Derzeit ist kein Lauf aktiv.")}</p>
          </div>
        )}
        {live && live.runs.length > 0 && (
          <ul className="m-cards" aria-label={text(locale, "Active runs", "Aktive Läufe")}>
            {live.runs.map((run) => (
              <li key={run.id}>
                <RunCard run={run} line={cardLine(run, live.devices, locale)} elapsed={elapsed} onOpen={() => onOpenRun(run.id, run.title)} />
              </li>
            ))}
          </ul>
        )}
        {live && live.devices.length > 0 && (
          <>
            <h2 className="m-section">{text(locale, "Devices", "Geräte")}</h2>
            <ul className="m-rows m-group">
              {live.devices.map((device) => (
                <DeviceRow key={device.id} device={device} seenAge={liveAge(device.lastSeenAt, live.generatedAt, elapsed)} />
              ))}
            </ul>
          </>
        )}
        {live && live.seats.length > 0 && <Seats seats={live.seats} />}
      </main>
    </div>
  );
}

function CountTiles({ counts }: { counts: OpsCounts }) {
  const locale = useLocale();
  return (
    <ul className="m-ops-counts" aria-label={text(locale, "Runs by state", "Läufe nach Status")}>
      {countTiles(counts, locale).map((tile) => (
        <li key={tile.key} className={`m-ops-count m-ops-count-${tile.tone}`}>
          <span className="m-ops-count-value">{tile.value}</span>
          <span className="m-ops-count-label">{tile.label}</span>
        </li>
      ))}
    </ul>
  );
}

function DeviceRow({ device, seenAge }: { device: OpsDevice; seenAge: ReturnType<typeof liveAge> }) {
  const locale = useLocale();
  const state = deviceState(device, locale);
  const seen = device.online ? "" : agoText(seenAge, locale);
  return (
    <li>
      <div className="m-row m-row-plain m-ops-row">
        <span className="m-row-text">
          <b>{device.name}</b>
          <span>
            {[device.owner?.name, device.clientVersion && `Version ${device.clientVersion}`,
              device.online ? `${slotsText(device, locale)} ${text(locale, "jobs", "Aufträge")}`
                : seen && text(locale, `seen ${seen}`, `zuletzt gesehen: ${seen}`)].filter(Boolean).join(" · ")}
          </span>
        </span>
        <span className="m-ops-labels">
          {device.outdated && <StatusLabel label={text(locale, "Outdated", "Veraltet")} tone="attention" />}
          <StatusLabel label={state.label} tone={state.tone} />
        </span>
      </div>
    </li>
  );
}

function Seats({ seats }: { seats: OpsSeat[] }) {
  const locale = useLocale();
  return (
    <>
      <h2 className="m-section">{text(locale, "Seats", "Lizenzen")}</h2>
      <ul className="m-rows m-group">
        {seats.map((seat) => (
          <SeatRow key={seat.user.id} seat={seat} />
        ))}
      </ul>
    </>
  );
}

function SeatRow({ seat }: { seat: OpsSeat }) {
  const locale = useLocale();
  const five = seatText(seat.fiveHourPct);
  const resets = seat.fiveHourResetsAt ? clockText(seat.fiveHourResetsAt, locale) : "";
  return (
    <li>
      <div className="m-row m-row-plain m-ops-row">
        <span className="m-row-text">
          <b>{seat.user.name}</b>
          <span>{seat.fiveHourResetsAt
            ? text(locale, `5-hour window resets at ${resets}`, `5-Stunden-Fenster, Zurücksetzung um ${resets}`)
            : text(locale, "5-hour window", "5-Stunden-Fenster")}</span>
        </span>
        {five.label && <StatusLabel label={five.label} tone={five.tone} />}
      </div>
    </li>
  );
}

function RunCard({ run, line, elapsed, onOpen }: { run: OpsRun; line: string; elapsed: number; onOpen: () => void }) {
  const locale = useLocale();
  const state = runStateLabel({ ...run, idleSeconds: run.idleSeconds === null ? null : run.idleSeconds + Math.round(elapsed) }, locale);
  const answer = runMainAction(run)?.label === "Answer";
  return (
    <section className={`m-panel m-ops-card m-ops-card-${state.tone}`} aria-label={run.title}>
      <header className="m-ops-card-head">
        <span className="m-row-text">
          <b>{run.title}</b>
          <span>{runMeta(run)}</span>
        </span>
        <StatusLabel label={state.label} tone={state.tone} title={state.title} />
      </header>
      {line && <p className="m-ops-line">{line}</p>}
      {state.title && run.state !== "working" && <p className="m-ops-why">{state.title}</p>}
      <button type="button" className={`${answer ? "m-primary" : "m-secondary"} m-full`} onClick={onOpen}>
        {answer ? text(locale, "Answer", "Antworten") : text(locale, "Open run", "Lauf öffnen")}
      </button>
    </section>
  );
}

function clockText(iso: string, locale: Locale): string {
  if (locale === "de") return formatLocaleClock(locale, iso, localTimeZone(), "");
  const at = new Date(iso);
  return Number.isNaN(at.getTime()) ? "" : at.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}
