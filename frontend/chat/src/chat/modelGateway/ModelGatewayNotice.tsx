import { useEffect, useState } from "react";
import {
  MODEL_GATEWAY_POLL_MS,
  MODEL_GATEWAY_STATE_URL,
  gatewayNotice,
  readGatewayState,
  type GatewayState,
} from "./modelGatewayState";

function useModelGatewayState(): GatewayState {
  const [state, setState] = useState<GatewayState>("unknown");
  useEffect(() => {
    let alive = true;
    const load = async () => {
      if (document.visibilityState === "hidden") return;
      try {
        const response = await fetch(MODEL_GATEWAY_STATE_URL, { credentials: "same-origin", headers: { Accept: "application/json" } });
        if (alive && response.ok) setState(readGatewayState(await response.json()));
      } catch {
        // The platform itself is unreachable: the chat shows that elsewhere, this notice stays as it was.
      }
    };
    void load();
    const timer = window.setInterval(load, MODEL_GATEWAY_POLL_MS);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, []);
  return state;
}

export function ModelGatewayNotice() {
  const notice = gatewayNotice(useModelGatewayState());
  if (!notice) return null;
  return (
    <div className="composer-notice composer-notice--gateway" role="status" data-testid="model-gateway-notice">
      <div className="composer-notice__body">
        <span className="composer-notice__label">{notice.label}</span>
        <span className="composer-notice__text">{notice.text}</span>
      </div>
    </div>
  );
}
