// The header bar: logo, Workspace switch, pinned areas, the switcher for all areas, setup progress, help, theme, account.
import { BrandGlyph } from "./BrandGlyph";
import { ThemeIcon } from "./ChatShellIcons";
import { resolveBranding } from "./branding";
import { DEFAULT_BRANDING } from "../features/branding/defaultBranding";
import { CompanionLogoTrigger } from "./companion/CompanionHost";
import { GlobalWorkspaceSwitch } from "./workspace/GlobalWorkspaceSwitch";
import { workspaceSectionHref } from "../features/projectsTab/workspaceSettingsLink";
import { useActiveWorkspace } from "../features/workspace/useActiveWorkspace";
import { useSetupProgress } from "./setup/useSetupProgress";
import type { ProjectOption } from "../chatOptionTypes";
import { text, useLocale } from "../i18n/index";
import { areaDirectory } from "./areaDirectory";
import { AREA_ICONS } from "./areaIconMap";
import { currentDestination, headerDestinations, setupTooltip } from "./areaNavigationModel";
import { AreaSwitcher } from "./AreaSwitcher";
import { HelpIcon, SettingsIcon } from "./AreaRailIcons";
import { RailAccount, type RailAccountProps } from "./RailAccount";
import type { WorkspaceDestination } from "./workspaceDestinations";
import type { WorkspaceArea } from "../features/workspace/workspaceAreas";

type Branding = {
  app_name: string;
  logo_url: string;
  logo_svg: string;
  enabled?: boolean;
};

/** A tenant brand with its own logo keeps it in the logo slot; otherwise the Octryx AI logo is shown. */
function hasCustomBrand(branding: Branding): boolean {
  const resolved = resolveBranding(branding);
  return resolved.enabled && (Boolean(resolved.logo_svg) || resolved.logo_url !== DEFAULT_BRANDING.logo_url);
}

type AreaRailProps = RailAccountProps & {
  activeBranding: Branding;
  activeArea: WorkspaceArea;
  brandFallbackLabel: string;
  chatTheme: "dark" | "light";
  currentUserCanReadWork: boolean;
  currentUserId?: string | null;
  projects?: ProjectOption[];
  fallbackWorkspaceId?: string | null;
  setChatTheme: (value: "dark" | "light") => void;
};

function RailDestinations({
  currentUserIsAdmin, currentUserCanReadWork, activeArea, openSettingsTab, setActiveArea,
}: Pick<AreaRailProps, "currentUserIsAdmin" | "currentUserCanReadWork" | "activeArea" | "openSettingsTab" | "setActiveArea">) {
  const locale = useLocale();
  const destinations = areaDirectory(currentUserIsAdmin, currentUserCanReadWork, locale);
  const current = currentDestination(destinations, activeArea);
  const open = (item: WorkspaceDestination) => {
    if (item.adminTab) openSettingsTab(item.adminTab);
    else setActiveArea(item.area);
  };
  return (
    <>
      {headerDestinations(destinations, activeArea).map((item) => {
        const Icon = AREA_ICONS[item.area];
        const active = item === current;
        return (
          <button key={item.area} type="button" className={`area-rail__btn ${active ? "is-active" : ""}`}
            title={item.label} aria-label={item.label} aria-current={active ? "page" : undefined} onClick={() => open(item)}>
            <Icon />
            <span className="area-rail__label">{item.label}</span>
          </button>
        );
      })}
      <AreaSwitcher destinations={destinations} current={current} onOpen={open} />
    </>
  );
}

function RailTools({ chatTheme, onOpenHelp, setChatTheme }: Pick<AreaRailProps, "chatTheme" | "onOpenHelp" | "setChatTheme">) {
  const locale = useLocale();
  const nextTheme = chatTheme === "dark" ? "light" : "dark";
  const themeLabel = text(locale, `Switch to ${nextTheme} theme`,
    nextTheme === "light" ? "Zum hellen Design wechseln" : "Zum dunklen Design wechseln");
  return (
    <>
      <button
        type="button"
        className="area-rail__theme"
        data-tooltip={text(locale, "Help", "Hilfe")}
        aria-label={text(locale, "Open page help", "Seitenhilfe öffnen")}
        onClick={onOpenHelp}
      >
        <HelpIcon />
      </button>
      <button type="button" className="area-rail__theme" data-tooltip={themeLabel} aria-label={themeLabel}
        onClick={() => setChatTheme(nextTheme)}>
        <ThemeIcon theme={chatTheme} />
      </button>
    </>
  );
}

export function AreaRail(props: AreaRailProps) {
  const {
    activeBranding, brandFallbackLabel, currentUserIsAdmin, currentUserId, projects = [], fallbackWorkspaceId = null,
    setActiveArea,
  } = props;
  const locale = useLocale();
  // The setup count of the Workspace this page shows, resolved like the Workspace switch and the setup guide.
  const [shownWorkspaceId] = useActiveWorkspace(projects, fallbackWorkspaceId);
  const setupProgress = useSetupProgress(currentUserIsAdmin, currentUserId, shownWorkspaceId || null);
  const currentProject = projects.find((project) => project.id === shownWorkspaceId);
  const fraction = /(\d+ of \d+)/.exec(setupProgress ?? "")?.[1].replace(" of ", "/") ?? "";
  const setupTip = setupTooltip(locale, setupProgress, currentProject?.name);
  const settingsLabel = text(locale, "Workspace settings", "Einstellungen des Arbeitsbereichs");

  return (
    <nav className="area-rail" aria-label={text(locale, "Workspace areas", "Bereiche des Arbeitsbereichs")}>
      {/* The logo is Octryx (the companion): a click opens its panel; Chat stays the first destination. */}
      <CompanionLogoTrigger className="area-rail__logo"
        glyph={hasCustomBrand(activeBranding)
          ? <BrandGlyph branding={activeBranding} fallbackLabel={brandFallbackLabel} /> : undefined} />
      <span className="area-rail__brand">{resolveBranding(activeBranding).app_name || DEFAULT_BRANDING.app_name}</span>
      <div className="area-rail__divider" />
      <GlobalWorkspaceSwitch projects={projects} fallbackWorkspaceId={fallbackWorkspaceId} allowGlobal={currentUserIsAdmin} />
      {currentUserIsAdmin && currentProject && !currentProject.private ? (
        <a className="area-rail__theme" href={workspaceSectionHref(currentProject.id, "overview")}
          aria-label={settingsLabel} data-tooltip={settingsLabel}>
          <SettingsIcon />
        </a>
      ) : null}
      <div className="area-rail__divider" />
      <RailDestinations {...props} />
      <div className="area-rail__spacer" />
      {setupProgress ? (
        <button type="button" className="area-rail__btn area-rail__setup" data-testid="rail-setup-progress"
          aria-label={`Setup ${fraction} · ${setupTip}`} data-tooltip={setupTip}
          onClick={() => setActiveArea("help")}>
          {/* Visible label, not only a tooltip; the same word in both languages. */}
          <span className="area-rail__setup-label">Setup</span>{" "}
          <span>{fraction}</span>
        </button>
      ) : null}
      <div className="area-rail__divider" />
      <RailTools {...props} />
      <RailAccount
        currentUserIsAdmin={currentUserIsAdmin}
        currentUserEmail={props.currentUserEmail}
        currentUserName={props.currentUserName}
        openSettingsTab={props.openSettingsTab}
        onOpenHelp={props.onOpenHelp}
        profileDropdownOpen={props.profileDropdownOpen}
        setActiveArea={setActiveArea}
        setProfileDropdownOpen={props.setProfileDropdownOpen}
      />
    </nav>
  );
}
