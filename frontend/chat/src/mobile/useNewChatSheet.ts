// State of the phone's new chat sheet: Workspace, Mac or Server, folder, billing, turn options, message and status.
import { useEffect, useMemo, useState } from "react";
import { readDevice, type MyDevice } from "../features/devices/devicesModel";
import {
  readDeviceRunsPolicy,
  type DeviceRunsPolicy,
} from "../features/devices/deviceRunsPolicyModel";
import { loadDevices, loadPolicy } from "./mobileApi";
import { billingOptions, type Billing } from "./mobileDeviceChats";
import { SERVER_TARGET } from "./mobileTurnOptions";
import { openNewChatDraft, writeNewChatPrompt } from "./newChatDraft";
import type { ServerOptions } from "./ServerOptionsBar";
import { useTurnOptions } from "./useTurnOptions";

export type LoadState = "loading" | "failed" | "ready";
// The answer for one Workspace; `policy` null: it could not be loaded or read.
type PolicyAnswer = { projectId: string; policy: DeviceRunsPolicy | null };

export function useNewChatSheetState(initialProjectId: string, projects: { id: string }[]) {
  const [draft] = useState(() => openNewChatDraft(initialProjectId, projects));
  const [projectId, showProjectId] = useState(draft.projectId);
  const [devices, setDevices] = useState<MyDevice[]>([]);
  const [devicesState, setDevicesState] = useState<LoadState>("loading");
  const [deviceId, setDeviceId] = useState("");
  const [folder, setFolder] = useState("");
  const [turnOptions, setTurnOptions] = useTurnOptions(null);
  const [serverOptions, setServerOptions] = useState<ServerOptions>({
    runtimeTargetId: "",
    thinkingLevel: "light",
  });
  const [policyAnswer, setPolicyAnswer] = useState<PolicyAnswer | null>(null);
  const [billing, setBilling] = useState<Billing>("governed");
  const [prompt, showPrompt] = useState(draft.prompt);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const setProjectId = (id: string) => {
    draft.projectId = id;
    showProjectId(id);
  };
  const setPrompt = (text: string) => {
    writeNewChatPrompt(draft, text);
    showPrompt(text);
  };
  // Opened before the Workspaces loaded: the chat takes its Workspace once they are there; a chosen one stays.
  useEffect(() => {
    if (projectId || !initialProjectId) return;
    draft.projectId = initialProjectId;
    showProjectId(initialProjectId);
    setServerOptions((current) => ({ ...current, runtimeTargetId: "" }));
  }, [draft, projectId, initialProjectId]);
  return {
    draft, projectId, setProjectId, devices, setDevices, devicesState, setDevicesState, deviceId, setDeviceId, folder,
    setFolder, turnOptions, setTurnOptions, serverOptions, setServerOptions, policyAnswer, setPolicyAnswer, billing,
    setBilling, prompt, setPrompt, busy, setBusy, error, setError,
  };
}

export type NewChatSheetState = ReturnType<typeof useNewChatSheetState>;

/** The person's Macs, connected ones first; without the list the chat can still run on the Server. */
function useDeviceList({ devicesState, setDevicesState, setDevices, setDeviceId }: NewChatSheetState) {
  useEffect(() => {
    if (devicesState !== "loading") return;
    loadDevices()
      .then((raw) => {
        const items = ((raw as { items?: unknown[] }).items ?? [])
          .map(readDevice)
          .filter((device): device is MyDevice => !!device && device.folders.length > 0);
        items.sort((a, b) => Number(b.connected) - Number(a.connected));
        setDevices(items);
        setDeviceId((current) => current || items[0]?.id || SERVER_TARGET);
        setDevicesState("ready");
      })
      .catch(() => {
        setDeviceId((current) => current || SERVER_TARGET);
        setDevicesState("failed");
      });
  }, [devicesState, setDevicesState, setDevices, setDeviceId]);
}

/** The device policy of the shown Workspace; an answer for another one counts as still loading. */
function useWorkspacePolicy({ projectId, policyAnswer, setPolicyAnswer }: NewChatSheetState) {
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    setPolicyAnswer(null);
    if (!projectId) return;
    let alive = true; // a late answer for the previous Workspace must not decide for this one
    const settle = (policy: DeviceRunsPolicy | null) => {
      if (alive) setPolicyAnswer({ projectId, policy });
    };
    loadPolicy(projectId).then((raw) => settle(readDeviceRunsPolicy(raw)), () => settle(null));
    return () => {
      alive = false;
    };
  }, [projectId, attempt, setPolicyAnswer]);
  const answer = policyAnswer?.projectId === projectId ? policyAnswer : null;
  const policyState: LoadState = !answer ? "loading" : answer.policy ? "ready" : "failed";
  return { policy: answer?.policy ?? null, policyState, retryPolicy: () => setAttempt((count) => count + 1) };
}

// Loads the person's Macs and the Workspace's device policy; keeps folder and billing valid for the chosen Mac.
export function useNewChatTargets(state: NewChatSheetState) {
  const { devices, deviceId, folder, setFolder, billing, setBilling, setDevicesState } = state;
  useDeviceList(state);
  const { policy, policyState, retryPolicy } = useWorkspacePolicy(state);
  const device = devices.find((item) => item.id === deviceId) ?? null;
  const options = useMemo(
    () => billingOptions(device, policy),
    [device, policy],
  );
  useEffect(() => {
    if (device && !device.folders.includes(folder))
      setFolder(device.folders[0] ?? "");
  }, [device, folder, setFolder]);
  useEffect(() => {
    if (options.length && !options.includes(billing)) setBilling(options[0]);
  }, [options, billing, setBilling]);
  return { device, options, policy, policyState, retryPolicy, retryDevices: () => setDevicesState("loading") };
}

export type NewChatTargets = ReturnType<typeof useNewChatTargets>;
