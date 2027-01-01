import { useState } from "react";

import { text, useLocale } from "../../../i18n/index";
import type { AdminTab } from "../../../features/governance/adminPanelTypes.governance";
import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import { cameFromOverview } from "./overviewReturn";

// Shown only on a page the models overview opened; the overview then restores its filter and row.
export function BackToOverview({ tab }: { tab: AdminTab }) {
  const locale = useLocale();
  const { openAdminTab } = useAdminNavigation();
  const [visible] = useState(() => cameFromOverview(tab));
  if (!visible) return null;
  return (
    <div>
      <button type="button" className="ds-link-button" data-testid="back-to-overview" onClick={() => openAdminTab("modelsOverview")}>
        {text(locale, "← Back to overview", "← Zurück zur Übersicht")}
      </button>
    </div>
  );
}
