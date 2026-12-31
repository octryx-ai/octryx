import { useState } from "react";

import { ChipListEditor } from "../../../features/settingsKit/SettingsKit";
import type { IntegrationSettings } from "./workspaceIntegrationsApi";
import { costCapValue, type Integration } from "./workspaceIntegrationsModel";

// The integration's callbacks (allowed hosts, the signing secret) and its daily cost cap. A new callback secret is
// shown once by the section, like a key.
export function IntegrationCallbackSettings({ integration, busy, onSave, onNewSecret }: {
  integration: Integration;
  busy: boolean;
  onSave: (settings: IntegrationSettings) => void;
  onNewSecret: () => void;
}) {
  const [cap, setCap] = useState(integration.dailyCostCapUsd === null ? "" : String(integration.dailyCostCapUsd));
  const capValue = costCapValue(cap);
  const capChanged = capValue !== integration.dailyCostCapUsd;
  return (
    <div className="admin-modal__stack" data-testid="integration-callbacks">
      <ChipListEditor label="Callback hosts" values={integration.callbackHosts} disabled={busy}
        testId="integration-callback-hosts" onChange={(hosts) => onSave({ callback_hosts: hosts })} />
      <p className="admin-panel__hint">
        {integration.hasCallbackSecret ? "Callbacks are signed with the callback secret." : "No callback secret yet: invocations cannot ask for a callback."}
      </p>
      <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={onNewSecret}>
        {integration.hasCallbackSecret ? "Replace callback secret" : "Create callback secret"}
      </button>
      <label className="admin-panel__field">
        Daily cost cap (USD, empty for none)
        <input className="admin-panel__input" inputMode="decimal" value={cap} onChange={(event) => setCap(event.target.value)} />
      </label>
      {capValue === undefined ? <p className="sk-err" role="alert">The cap is a number of dollars.</p> : null}
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary"
        disabled={busy || capValue === undefined || !capChanged} onClick={() => onSave({ daily_cost_cap_usd: capValue ?? null })}>
        Save cost cap
      </button>
    </div>
  );
}
