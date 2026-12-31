import type { ReactNode } from "react";
import { Icon } from "@iconify/react";
import { siMatrix, siSonatype, siTelegram } from "simple-icons";
import { providerBrands } from "../../providers/installedBrands";
import { adminBrandIcons } from "../format/brands";

const CONNECTOR_BRANDS = providerBrands.filter((brand) => !brand.automationOnly);

export const CONNECTOR_ICONS: Record<string, ReactNode> = {
  ...Object.fromEntries(CONNECTOR_BRANDS.map((brand) => [brand.key, brand.icon])),
  nexus: adminBrandIcons.nexus,
  system: (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M4 6h16v12H4z" />
      <path d="M8 10l2 2-2 2" />
      <path d="M12 14h4" />
    </svg>
  ),
};

export const CONNECTOR_COLORS: Record<string, string> = {
  ...Object.fromEntries(CONNECTOR_BRANDS.map((brand) => [brand.key, brand.color])),
  nexus: `#${siSonatype.hex}`,
  system: "#64748B",
};

const CHANNEL_ICONS: Record<string, ReactNode> = {
  email: (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <rect x="2" y="4" width="20" height="16" rx="2" />
      <path d="M2 7l10 7 10-7" />
    </svg>
  ),
  teams: adminBrandIcons.teams,
  slack: adminBrandIcons.slack,
  telegram: adminBrandIcons.telegram,
  matrix: adminBrandIcons.matrix,
};

const CHANNEL_COLORS: Record<string, string> = {
  email: "#5b7cfa",
  teams: "#6264A7",
  slack: "#4A154B",
  telegram: `#${siTelegram.hex}`,
  matrix: `#${siMatrix.hex}`,
};

const FALLBACK_CHANNEL_ICON = (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.8"
    strokeLinecap="round"
    strokeLinejoin="round"
  >
    <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
  </svg>
);

function getChannelIconKey(pluginId: string) {
  return Object.keys(CHANNEL_ICONS).find((key) =>
    pluginId.toLowerCase().includes(key),
  );
}

export function renderChannelIcon(pluginId: string): ReactNode {
  const iconKey = getChannelIconKey(pluginId);
  return CHANNEL_ICONS[iconKey ?? ""] ?? FALLBACK_CHANNEL_ICON;
}

export function getChannelIconColor(pluginId: string): string {
  return CHANNEL_COLORS[getChannelIconKey(pluginId) ?? ""] ?? "#6B7280";
}

function getMcpVendorKey(vendor?: string | null, name?: string): string {
  const value = `${vendor || ""} ${name || ""}`.toLowerCase();
  if (value.includes("upstash") || value.includes("context7"))
    return "context7";
  if (value.includes("cloudflare")) return "cloudflare";
  if (value.includes("microsoft") || value.includes("azure")) return "azure";
  if (value.includes("aws")) return "aws";
  if (value.includes("terraform") || value.includes("hashicorp"))
    return "terraform";
  return "generic";
}

export function renderMcpIcon(
  vendor?: string | null,
  name?: string,
): ReactNode {
  switch (getMcpVendorKey(vendor, name)) {
    case "context7":
      return <Icon icon="lucide:book-open-text" width="20" height="20" />;
    case "cloudflare":
      return <Icon icon="lucide:cloud" width="20" height="20" />;
    case "azure":
      return <Icon icon="lucide:server-cog" width="20" height="20" />;
    case "aws":
      return <Icon icon="lucide:cloud-lightning" width="20" height="20" />;
    case "terraform":
      return <Icon icon="lucide:blocks" width="20" height="20" />;
    default:
      return <Icon icon="lucide:plug-zap" width="20" height="20" />;
  }
}

export function getMcpIconColor(vendor?: string | null, name?: string): string {
  switch (getMcpVendorKey(vendor, name)) {
    case "context7":
      return "#10B981";
    case "cloudflare":
      return "#F97316";
    case "azure":
      return "#0078D4";
    case "aws":
      return "#FF9900";
    case "terraform":
      return "#7C3AED";
    default:
      return "#64748B";
  }
}
