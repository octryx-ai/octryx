// The account button of the header and its menu.
import { useEffect, useRef, type ComponentType } from "react";
import type { AdminTab } from "../features/governance/adminPanelTypes.governance";
import type { WorkspaceArea } from "../features/workspace/workspaceAreas";
import { LanguageSelect } from "../i18n/LanguageSelect";
import { text, useLocale } from "../i18n/index";
import { openPersonalTab } from "./devices/personalSettingsTab";
import { DevicesIcon, HelpIcon, ObservabilityIcon, ProfileIcon, SettingsIcon } from "./AreaRailIcons";

type RailMenuProps = {
  currentUserIsAdmin: boolean;
  currentUserEmail: string;
  openSettingsTab: (tab: AdminTab, area?: Exclude<WorkspaceArea, "chat" | "work">) => void;
  onOpenHelp: () => void;
  setActiveArea: (value: WorkspaceArea) => void;
  setProfileDropdownOpen: (value: boolean | ((value: boolean) => boolean)) => void;
};

export type RailAccountProps = RailMenuProps & { currentUserName: string; profileDropdownOpen: boolean };

function RailMenuItem({ icon: Icon, label, onClick }: { icon: ComponentType; label: string; onClick: () => void }) {
  return (
    <button type="button" className="profile-dropdown__item" onClick={onClick}>
      <Icon />
      <span>{label}</span>
    </button>
  );
}

function RailAccountMenu({
  currentUserIsAdmin, currentUserEmail, openSettingsTab, onOpenHelp, setActiveArea, setProfileDropdownOpen,
}: RailMenuProps) {
  const locale = useLocale();
  const close = (then: () => void) => () => {
    setProfileDropdownOpen(false);
    then();
  };
  const openPersonal = (tab: "profile" | "devices") => close(() => {
    openPersonalTab(tab);
    setActiveArea("personal");
  });
  return (
    <div className="profile-dropdown profile-dropdown--rail" onClick={(event) => event.stopPropagation()}>
      <div className="profile-dropdown__header">
        <div className="profile-dropdown__email">{currentUserEmail}</div>
        <div className="profile-dropdown__label">{text(locale, "Personal account", "Persönliches Konto")}</div>
      </div>
      <div className="profile-dropdown__divider" />
      {/* Profile holds the linked accounts, My settings the devices. */}
      <RailMenuItem icon={ProfileIcon} label={text(locale, "Profile", "Profil")} onClick={openPersonal("profile")} />
      <RailMenuItem icon={DevicesIcon} label={text(locale, "My settings", "Meine Einstellungen")} onClick={openPersonal("devices")} />
      {currentUserIsAdmin ? (
        <RailMenuItem icon={SettingsIcon} label={text(locale, "Platform settings", "Plattformeinstellungen")}
          onClick={close(() => openSettingsTab("projects", "admin"))} />
      ) : null}
      {currentUserIsAdmin ? (
        <RailMenuItem icon={ObservabilityIcon} label={text(locale, "Usage & costs", "Nutzung & Kosten")}
          onClick={close(() => openSettingsTab("usage", "operations"))} />
      ) : null}
      <RailMenuItem icon={HelpIcon} label={text(locale, "Setup guide", "Einrichtungsanleitung")}
        onClick={close(() => setActiveArea("help"))} />
      <RailMenuItem icon={HelpIcon} label={text(locale, "Help for this page", "Hilfe zu dieser Seite")} onClick={close(onOpenHelp)} />
      <div className="profile-dropdown__divider" />
      <LanguageSelect className="profile-dropdown__language" />
      <div className="profile-dropdown__divider" />
      <button
        type="button"
        className="profile-dropdown__item profile-dropdown__item--danger"
        onClick={() => {
          window.location.href = "/chat/logout";
        }}
      >
        <svg viewBox="0 0 20 20" aria-hidden="true">
          <path d="M7.5 10h9M13.5 7l3 3-3 3" />
          <path d="M12 4H5.5A1.5 1.5 0 0 0 4 5.5v9A1.5 1.5 0 0 0 5.5 16H12" />
        </svg>
        <span>{text(locale, "Log out", "Abmelden")}</span>
      </button>
    </div>
  );
}

export function RailAccount({ currentUserName, profileDropdownOpen, setProfileDropdownOpen, ...menu }: RailAccountProps) {
  const locale = useLocale();
  const accountRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const account = accountRef.current;
    if (!profileDropdownOpen || !account) return;
    const dismiss = (event: Event) => {
      if (!account.contains(event.target as Node)) setProfileDropdownOpen(false);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.stopPropagation();
      setProfileDropdownOpen(false);
      account.querySelector("button")?.focus();
    };
    document.addEventListener("pointerdown", dismiss);
    document.addEventListener("focusin", dismiss);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", dismiss);
      document.removeEventListener("focusin", dismiss);
      document.removeEventListener("keydown", escape);
    };
  }, [profileDropdownOpen, setProfileDropdownOpen]);
  const accountLabel = text(locale, "Account", "Konto");
  return (
    <div className="area-rail__account-shell" ref={accountRef}>
      <button
        type="button"
        className={`area-rail__btn area-rail__account ${profileDropdownOpen ? "area-rail__account--open" : ""}`}
        data-tooltip={currentUserName || accountLabel}
        aria-label={accountLabel}
        aria-expanded={profileDropdownOpen}
        onClick={() => setProfileDropdownOpen((value) => !value)}
      >
        <span>{currentUserName[0]?.toUpperCase() || "U"}</span>
      </button>
      {profileDropdownOpen ? <RailAccountMenu {...menu} setProfileDropdownOpen={setProfileDropdownOpen} /> : null}
    </div>
  );
}
