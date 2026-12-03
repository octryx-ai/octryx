import { useEffect, useState } from "react";

import { StatusLabel } from "../../../../layout/StatusLabel";
import { gatewayHealthLine, loadGatewayHealth, type GatewayHealth } from "./gatewayHealthModel";

// Loaded on its own: it shows while LiteLLM is down and the model list cannot load.
export function GatewayHealthStatus({ refreshKey }: { refreshKey: number }) {
  const [health, setHealth] = useState<GatewayHealth | null>(null);
  useEffect(() => {
    let alive = true;
    loadGatewayHealth().then((payload) => alive && setHealth(payload.health), () => alive && setHealth(null));
    return () => { alive = false; };
  }, [refreshKey]);
  if (!health) return null;
  const line = gatewayHealthLine(health);
  return (
    <p className="admin-panel__hint" data-testid="model-gateway-health">
      <StatusLabel label={line.label} tone={line.tone} /> {line.text}
    </p>
  );
}
