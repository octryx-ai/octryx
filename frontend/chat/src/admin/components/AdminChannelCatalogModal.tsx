import { channelHelp } from "./channelHelp";
import type { ReactNode } from "react";
import { text, useLocale } from "../../i18n/index";
import { SidePanel } from "../../layout/SidePanel";
import type { AdminChannelRow } from "./channelTypes";

type AdminChannelCatalogModalProps = {
  open: boolean;
  close: () => void;
  availableChannels: AdminChannelRow[];
  search: string;
  setSearch: (value: string) => void;
  filteredAvailableChannels: AdminChannelRow[];
  getChannelIconColor: (pluginId: string) => string;
  renderChannelIcon: (pluginId: string) => ReactNode;
  onSelect: (channel: AdminChannelRow) => void;
};

function ChannelSearch({
  search,
  setSearch,
}: Pick<AdminChannelCatalogModalProps, "search" | "setSearch">) {
  const label = text(useLocale(), "Search channels", "Kanäle durchsuchen");
  return (
    <label className="thread-search thread-search--inline">
      <svg viewBox="0 0 20 20" aria-hidden="true">
        <circle cx="9" cy="9" r="5.5" />
        <path d="M13.2 13.2 17 17" />
      </svg>
      <input
        type="search"
        value={search}
        onChange={(event) => setSearch(event.target.value)}
        placeholder={label}
        aria-label={label}
      />
    </label>
  );
}

function ChannelOption({
  channel,
  getChannelIconColor,
  renderChannelIcon,
  onSelect,
}: { channel: AdminChannelRow } & Pick<
  AdminChannelCatalogModalProps,
  "getChannelIconColor" | "renderChannelIcon" | "onSelect"
>) {
  const locale = useLocale();
  return (
    <button
      type="button"
      className="admin-option-card"
      onClick={() => onSelect(channel)}
    >
      <div
        className="admin-option-card__icon"
        style={{
          color: getChannelIconColor(channel.plugin_id),
        }}
      >
        {renderChannelIcon(channel.plugin_id)}
      </div>
      <div className="admin-option-card__body">
        <div className="admin-option-card__title">{channel.name}</div>
        {channel.description ? (
          <div className="admin-option-card__desc">{channelHelp(locale, channel.description)}</div>
        ) : null}
      </div>
    </button>
  );
}

export function AdminChannelCatalogModal({
  open,
  close,
  availableChannels,
  search,
  setSearch,
  filteredAvailableChannels,
  getChannelIconColor,
  renderChannelIcon,
  onSelect,
}: AdminChannelCatalogModalProps) {
  const locale = useLocale();
  if (!open) {
    return null;
  }

  // Choosing a channel to add happens in the one side panel over the list.
  return (
    <SidePanel title={text(locale, "Add channel", "Kanal hinzufügen")} onClose={close} testId="channel-catalog-panel"
      footer={(
        <button type="button" className="admin-panel__action-btn" onClick={close}>
          {text(locale, "Cancel", "Abbrechen")}
        </button>
      )}
    >
          {availableChannels.length === 0 ? (
            <div className="admin-panel__empty-state">
              {text(locale, "No channel templates are available.", "Es sind keine Kanalvorlagen verfügbar.")}
            </div>
          ) : (
            <>
              <ChannelSearch search={search} setSearch={setSearch} />
              {filteredAvailableChannels.length === 0 ? (
                <div className="admin-panel__empty-state">
                  {text(locale, "No channels match your search.", "Keine Kanäle entsprechen Ihrer Suche.")}
                </div>
              ) : (
                <div className="admin-option-list">
                  {filteredAvailableChannels.map((channel) => (
                    <ChannelOption
                      key={`${channel.plugin_id}-${channel.name}`}
                      channel={channel}
                      getChannelIconColor={getChannelIconColor}
                      renderChannelIcon={renderChannelIcon}
                      onSelect={onSelect}
                    />
                  ))}
                </div>
              )}
            </>
          )}
    </SidePanel>
  );
}
