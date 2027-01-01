import { providerFacts } from "../../../providers/installedFacts";
import type { ReactNode } from "react";

import { adminBrandColors, adminBrandIcons } from "../../../features/format/brands";

// The brand square used on every Automation card (automation concept v2): the real simple-icons glyph in its brand
// colour, with plain glyphs only where no brand mark exists (any JSON, SQL Server, actions).
const WEBHOOK_GLYPH = (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.8"
    strokeLinecap="round"
    strokeLinejoin="round"
  >
    <path d="M9 7a3 3 0 1 1 4.5 2.6L16 14" />
    <circle cx="17.5" cy="16.5" r="2.5" />
    <path d="M6.5 14.5 5 17a2.5 2.5 0 1 0 4 1.5h6" />
  </svg>
);
const DATABASE_GLYPH = (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.8"
    strokeLinecap="round"
    strokeLinejoin="round"
  >
    <ellipse cx="12" cy="6" rx="7" ry="3" />
    <path d="M5 6v12c0 1.7 3.1 3 7 3s7-1.3 7-3V6" />
    <path d="M5 12c0 1.7 3.1 3 7 3s7-1.3 7-3" />
  </svg>
);
const ACTION_GLYPH = (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.8"
    strokeLinecap="round"
    strokeLinejoin="round"
  >
    <path d="M7 4l12 8-12 8z" />
  </svg>
);

type AutomationMark = { glyph: ReactNode; color: string };
const WEBHOOK_MARK: AutomationMark = { glyph: WEBHOOK_GLYPH, color: "#64748B" };
const DATABASE_MARK: AutomationMark = { glyph: DATABASE_GLYPH, color: "#475569" };

/** The mark of a provider pack, or the plain one when this build does not have the pack. */
function providerMark(key: string, plain: AutomationMark): AutomationMark {
  return adminBrandIcons[key] ? { glyph: adminBrandIcons[key], color: adminBrandColors[key] } : plain;
}

const ICONS: Record<string, AutomationMark> = {
  alertmanager: providerMark("prometheus", WEBHOOK_MARK),
  prometheus: providerMark("prometheus", WEBHOOK_MARK),
  grafana: providerMark("grafana", WEBHOOK_MARK),
  datadog: providerMark("datadog", WEBHOOK_MARK),
  pagerduty: providerMark("pagerduty", WEBHOOK_MARK),
  sentry: providerMark("sentry", WEBHOOK_MARK),
  generic: WEBHOOK_MARK,
  webhook: WEBHOOK_MARK,
  ...Object.fromEntries(providerFacts.flatMap(({ key, polledSource }) => polledSource ? [[polledSource.source, providerMark(key, WEBHOOK_MARK)]] : [])),
  postgresql: providerMark("postgres", DATABASE_MARK),
  mysql: { glyph: adminBrandIcons.mysql, color: adminBrandColors.mysql },
  mariadb: { glyph: adminBrandIcons.mariadb, color: adminBrandColors.mariadb },
  snowflake: {
    glyph: adminBrandIcons.snowflake,
    color: adminBrandColors.snowflake,
  },
  mssql: { glyph: DATABASE_GLYPH, color: "#A91D22" },
  database: DATABASE_MARK,
  action: { glyph: ACTION_GLYPH, color: "#64748B" },
  teams: { glyph: adminBrandIcons.teams, color: "#6264A7" },
  slack: { glyph: adminBrandIcons.slack, color: "#4A154B" },
};

export function AutomationIcon({
  kind,
  small = false,
}: {
  kind: string;
  small?: boolean;
}) {
  const icon = ICONS[kind] ?? ICONS.webhook;
  return (
    <span
      className={`automation-icon${small ? " automation-icon--small" : ""}`}
      style={{ background: icon.color }}
      aria-hidden="true"
    >
      {icon.glyph}
    </span>
  );
}
