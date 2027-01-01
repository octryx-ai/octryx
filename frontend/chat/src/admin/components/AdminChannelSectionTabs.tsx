import { text, useLocale } from "../../i18n/index";
import { SegmentedTabs } from "../../layout/SegmentedTabs";
import "../../features/settingsKit/adminChannels.css";

export type AdminChannelSection = "overview" | "alerts" | "voice" | "outbound" | "sessions";

const SECTIONS: Array<{ id: AdminChannelSection; label: string }> = [
  { id: "overview", label: "Overview" },
  // Where a Workspace's run and device problems are sent (email, Slack, Teams).
  { id: "alerts", label: "Problem alerts" },
  // The Call agents settings were unreachable (no nav entry); they live with the channels now.
  { id: "voice", label: "Voice calls" },
  { id: "outbound", label: "Outbound messages" },
  { id: "sessions", label: "Channel sessions" },
];

const GERMAN_LABELS: Record<AdminChannelSection, string> = {
  overview: "Übersicht",
  alerts: "Problemmeldungen",
  voice: "Sprachanrufe",
  outbound: "Ausgehende Nachrichten",
  sessions: "Kanalsitzungen",
};

// The views of the Channels page: the shared SegmentedTabs, small, as the page's second level.
// On a narrow screen the tabs wrap, so every view stays visible.
export function AdminChannelSectionTabs({
  value,
  onChange,
}: {
  value: AdminChannelSection;
  onChange: (section: AdminChannelSection) => void;
}) {
  const locale = useLocale();
  return (
    <div className="admin-channels__sections">
      <SegmentedTabs
        label={text(locale, "Channel sections", "Kanalbereiche")}
        size="small"
        idPrefix="channel-section"
        testId="channel-sections"
        value={value}
        onChange={(key) => onChange(key as AdminChannelSection)}
        tabs={SECTIONS.map((section) => ({ key: section.id, label: text(locale, section.label, GERMAN_LABELS[section.id]) }))}
      />
    </div>
  );
}
