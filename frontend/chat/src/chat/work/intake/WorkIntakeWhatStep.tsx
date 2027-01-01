import type { IntakeDiscovery, IntakeDraft } from "../../../features/work/intake/workIntakeDraft";
import { providerWork } from "../../providers/installedWork";
import { useFlowText } from "../flows/flowText";

export function WhatStep({ draft, found, count, update }: {
  draft: IntakeDraft; found: IntakeDiscovery | null; count: number | null; update: (patch: Partial<IntakeDraft>) => void;
}) {
  const { t } = useFlowText();
  const What = providerWork.find((pack) => pack.key === draft.source_type)?.intake?.What;
  if (What) return <What what={draft.what} found={found} count={count}
    set={(patch) => update({ what: { ...draft.what, ...patch } })} />;
  return <div className="admin-panel__field" data-testid="intake-connector-operation">
    <span>{t("Read operation", "Leseoperation")}</span>
    <strong>{found?.operation ?? draft.connection_id}</strong>
    <p className="work-intake__muted">{t("Only records allowed by this connection are imported.",
      "Nur für diese Verbindung freigegebene Einträge werden importiert.")}</p>
  </div>;
}
