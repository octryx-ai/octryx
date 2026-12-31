import { useEffect, useState } from "react";

import { loadMyDevices } from "../../features/devices/devicesApi";
import { readMyDevices } from "../../features/devices/devicesModel";
import { runsOnOwnDevice, type ExecutionTarget } from "../../features/devices/executionTarget";
import { deviceAccess, type DeviceList } from "../devices/deviceAccess";

export type RunDevice = { name: string | null; unlisted: boolean };

async function readDeviceList(deviceId: string): Promise<DeviceList> {
  try {
    const items = readMyDevices(await loadMyDevices())?.items;
    // A failed read is not an empty list: it must not make a saved device look removed.
    if (items) return { state: "ready", items, readFor: deviceId };
  } catch {
    // Reported as a failed read below.
  }
  return { state: "failed", items: [], readFor: deviceId };
}

/** Name and reachability of the chat's own-device target for the folded settings; the Server and the pool ask nothing. */
export function useRunDevice(target: ExecutionTarget): RunDevice {
  const deviceId = target.kind === "device" && runsOnOwnDevice(target) ? target.deviceId : "";
  const [list, setList] = useState<DeviceList>({ state: "loading", items: [], readFor: "" });

  useEffect(() => {
    if (!deviceId) return undefined;
    let current = true;
    void readDeviceList(deviceId).then((next) => { if (current) setList(next); });
    return () => { current = false; };
  }, [deviceId]);

  return {
    name: list.items.find((device) => device.id === deviceId)?.name ?? null,
    unlisted: deviceId !== "" && deviceAccess(target, list) === "unlisted",
  };
}
