// Parts of the phone's new chat sheet: its header, where the chat runs, the Server's model and thinking, and a Mac's
// folder, billing and turn options.
import type { MyDevice } from "../features/devices/devicesModel";
import { text, useLocale } from "../i18n/index";
import { Icon } from "./icons";
import { routeText } from "./mobileChatText";
import { billingLabel, folderName, type Billing } from "./mobileDeviceChats";
import { SERVER_TARGET } from "./mobileTurnOptions";
import { ServerOptionsBar } from "./ServerOptionsBar";
import { TurnOptionsBar } from "./TurnOptionsBar";
import type { NewChatSheetState } from "./useNewChatSheet";

export function DeviceField({ state, onRetry }: { state: NewChatSheetState; onRetry: () => void }) {
  const locale = useLocale();
  const { devices, deviceId, setDeviceId, devicesState } = state;
  return (
    <>
      <label htmlFor="m-device">{text(locale, "Run on", "Ausführen auf")}</label>
      <select className="m-select" id="m-device" value={deviceId} onChange={(event) => setDeviceId(event.target.value)}>
        {!deviceId && <option value="" disabled>{text(locale, "Loading your Macs…", "Deine Macs werden geladen…")}</option>}
        {devices.map((item) => (
          <option key={item.id} value={item.id}>{item.name}{item.connected ? "" : " (offline)"}</option>
        ))}
        <option value={SERVER_TARGET}>{text(locale, "Octryx server", "Octryx-Server")}</option>
      </select>
      {devicesState === "failed" && (
        <>
          <p className="m-error" role="alert">
            {text(locale, "Your Macs could not be loaded.", "Deine Macs konnten nicht geladen werden.")}
          </p>
          <RetryButton onRetry={onRetry} />
        </>
      )}
    </>
  );
}

export function FolderField({ state, device }: { state: NewChatSheetState; device: MyDevice | null }) {
  const locale = useLocale();
  return (
    <>
      <label htmlFor="m-folder">{text(locale, "Folder", "Ordner")}</label>
      <select className="m-select" id="m-folder" value={state.folder} onChange={(event) => state.setFolder(event.target.value)}>
        {(device?.folders ?? []).map((path) => <option key={path} value={path}>{folderName(path)}</option>)}
      </select>
    </>
  );
}

export function ServerFields({ state }: { state: NewChatSheetState }) {
  const { projectId, serverOptions, setServerOptions } = state;
  return (
    <ServerOptionsBar
      projectId={projectId}
      options={serverOptions}
      onChange={(patch) => setServerOptions((current) => ({ ...current, ...patch }))}
    />
  );
}

export function MacTurnOptions({ state, device, options }: { state: NewChatSheetState; device: MyDevice | null; options: Billing[] }) {
  const locale = useLocale();
  const { billing, setBilling, turnOptions, setTurnOptions, projectId } = state;
  const label = (option: Billing) => routeText(locale, billingLabel(option));
  return (
    <TurnOptionsBar
      options={turnOptions}
      onChange={setTurnOptions}
      projectId={projectId}
      profile={billing}
      deviceId={device?.id ?? ""}
      // Only a billing this Mac and Workspace offer is named as chosen.
      summaryLead={options.includes(billing) ? label(billing) : undefined}
    >
      <label htmlFor="m-billing">{text(locale, "Billing", "Abrechnung")}</label>
      <select className="m-select" id="m-billing" value={billing} disabled={!options.length}
        onChange={(event) => setBilling(event.target.value as Billing)}>
        {options.map((option) => <option key={option} value={option}>{label(option)}</option>)}
      </select>
    </TurnOptionsBar>
  );
}

export function RetryButton({ onRetry }: { onRetry: () => void }) {
  const locale = useLocale();
  return <button type="button" className="m-secondary" onClick={onRetry}>{text(locale, "Try again", "Erneut versuchen")}</button>;
}

export function NewChatHeader({ onClose }: { onClose: () => void }) {
  const locale = useLocale();
  return (
    <header className="m-top">
      <button type="button" className="m-icon-button" aria-label={text(locale, "Close", "Schließen")} onClick={onClose}>
        <Icon name="close" size={20} />
      </button>
      <div className="m-top-text">
        <strong>{text(locale, "New chat", "Neuer Chat")}</strong>
      </div>
    </header>
  );
}
