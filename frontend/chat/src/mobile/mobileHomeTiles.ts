// The Home tiles: counts of runs, Work items, Macs (each only when the person can see it) and the session pool.
import type { MyDevice } from "../features/devices/devicesModel";
import { text, type Locale } from "../i18n/index";
import type { HomeTile } from "./HomePage";
import { runCounts, type RunListRow } from "./mobileRuns";
import { inWorkspace } from "./mobileWorkspace";

type HomeTileFacts = {
  runRows: RunListRow[] | null;
  workspace: string;
  openTasks: number | null;
  myTasks: number | null;
  devices: MyDevice[] | null;
  onlineMacs: number;
  // Pool entries the attention list carries for the person's Workspaces.
  poolWaiting: number;
  onOpenRuns: () => void;
  onOpenWork: (mine: boolean) => void;
  onOpenDevices: () => void;
  onOpenPool: () => void;
};

function runsTile({ runRows, workspace, onOpenRuns }: HomeTileFacts, locale: Locale): HomeTile {
  const counts = runCounts((runRows ?? []).filter((row) => inWorkspace(row.projectId, workspace)));
  return {
    key: "runs",
    label: "Runs",
    value: counts.active,
    hint: counts.needs
      ? text(locale, `${counts.needs} waiting for you`, `${counts.needs} ${counts.needs === 1 ? "wartet" : "warten"} auf dich`)
      : text(locale, "going on", "in Arbeit"),
    tone: counts.needs ? "attention" : undefined,
    onOpen: onOpenRuns,
  };
}

function macsTile(devices: MyDevice[], onlineMacs: number, onOpen: () => void, locale: Locale): HomeTile {
  const online = onlineMacs ? text(locale, "ready for jobs", "bereit für Aufträge") : text(locale, "all offline", "alle offline");
  return {
    key: "macs",
    label: "Macs online",
    value: text(locale, `${onlineMacs} of ${devices.length}`, `${onlineMacs} von ${devices.length}`),
    hint: devices.length ? online : text(locale, "none connected yet", "noch keiner verbunden"),
    onOpen,
  };
}

/** Only what the person can see becomes a tile (Work items need the Work operator role; Macs need a device). */
export function homeTiles(facts: HomeTileFacts, locale: Locale = "en"): HomeTile[] {
  const { runRows, openTasks, myTasks, devices, onlineMacs, poolWaiting, onOpenWork, onOpenDevices, onOpenPool } = facts;
  const open = text(locale, "open", "offen");
  const tiles: HomeTile[] = [];
  if (runRows !== null) tiles.push(runsTile(facts, locale));
  if (openTasks !== null)
    tiles.push({ key: "work", label: text(locale, "Work items", "Work Items"), value: openTasks, hint: open, onOpen: () => onOpenWork(false) });
  if (myTasks !== null)
    tiles.push({ key: "mine", label: text(locale, "Assigned to you", "Dir zugewiesen"), value: myTasks, hint: open, onOpen: () => onOpenWork(true) });
  if (devices !== null) tiles.push(macsTile(devices, onlineMacs, onOpenDevices, locale));
  tiles.push({
    key: "pool",
    label: text(locale, "Session pool", "Sitzungspool"),
    value: poolWaiting,
    hint: poolWaiting ? text(locale, "waiting to be taken over", "warten auf Übernahme") : text(locale, "none waiting", "keine wartet"),
    tone: poolWaiting ? "attention" : undefined,
    onOpen: onOpenPool,
  });
  return tiles;
}
