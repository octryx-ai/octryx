import { text, useLocale } from "../../../i18n/index";
import { confirmSettingsChange } from "../../../features/workspace/workspaceDraft";
import { useEffect, useRef, useState } from "react";

import { SegmentedTabs } from "../../../layout/SegmentedTabs";
import type { AdminProjectQuality } from "../../types/projectQualityTypes";
import type { AdminTab } from "../../../features/governance/adminPanelTypes.governance";
import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import "../../../features/settingsKit/settingsKit.css";
import { ProjectSettingsSectionContent } from "./ProjectSettingsSectionContent";
import {
  PROJECT_SETTINGS_GROUPS,
  projectSettingsGroupOf,
  projectSettingsSectionLabel,
  resolveProjectSettingsTab,
  type ProjectSettingsTab,
} from "../../../features/projectsTab/projectSettingsSections";
import { takeWorkspaceSettingsRequest, type WorkspaceSettingsFocus } from "../../../features/projectsTab/workspaceSettingsLink";

type WorkspaceSettingsPageProps = {
  ctx: Record<string, unknown>;
  project: AdminProjectQuality;
  isAdmin: boolean;
  onBack: () => void;
};

// Sections whose values start on the platform, and the Admin page that owns them. Presentation only: the server
// authorizes every read and write.
type PlatformSourceText = { text: string; textDe: string; tab: AdminTab; label: string; labelDe: string };
const PLATFORM_SOURCES: Partial<Record<ProjectSettingsTab, PlatformSourceText>> = {
  models: { text: "Models come from the platform catalog.", textDe: "Modelle stammen aus dem Katalog der Plattform.",
    tab: "modelCatalog", label: "Model catalog", labelDe: "Modellkatalog" },
  agents: { text: "Platform agents and skills are shared by all Workspaces.",
    textDe: "Agenten und Skills der Plattform stehen allen Workspaces zur Verfügung.", tab: "agents", label: "Agents", labelDe: "Agenten" },
  voice: { text: "Voice providers are set up on the platform.", textDe: "Sprachanbieter werden auf der Plattform eingerichtet.",
    tab: "tts", label: "Voice & speech", labelDe: "Stimme und Sprache" },
  connectors: { text: "Platform connectors are shared by all Workspaces.",
    textDe: "Konnektoren der Plattform stehen allen Workspaces zur Verfügung.", tab: "connectors", label: "Connectors", labelDe: "Konnektoren" },
  rules: { text: "Platform policies also apply to this Workspace.", textDe: "Richtlinien der Plattform gelten auch für diesen Workspace.",
    tab: "cedarPolicies", label: "Policies", labelDe: "Richtlinien" },
};

function PlatformSource({ section, isAdmin }: { section: ProjectSettingsTab; isAdmin: boolean }) {
  const locale = useLocale();
  const { openAdminTab } = useAdminNavigation();
  const source = PLATFORM_SOURCES[section];
  if (!source) return null;
  return (
    <p className="sk-hint workspace-settings__source" data-testid="workspace-platform-source">
      {text(locale, source.text, source.textDe)}{" "}
      {isAdmin ? (
        <button type="button" className="sk-link" data-testid="workspace-platform-link" onClick={() => openAdminTab(source.tab)}>
          {text(locale, "Open platform ", "Auf der Plattform öffnen: ")}{text(locale, source.label, source.labelDe)}
        </button>
      ) : text(locale, "Managed by platform admins.", "Wird von Plattform-Admins verwaltet.")}
    </p>
  );
}

const groupNames: Record<string, string> = {
  general: "Übersicht", access: "Zugriff", ai: "Modelle und Agenten", data: "Daten", rules: "Regeln und Überwachung",
};

const sectionNames: Record<ProjectSettingsTab, string> = {
  overview: "Übersicht", diagnostics: "Diagnose", access: "Zugriff", roles: "Rollen",
  integrations: "Integrationen", plugins: "Plugins", models: "Modelle", agents: "Agenten und Skills",
  coding: "Coding", voice: "Sprache", connectors: "Verbindungen", knowledge: "Wissen",
  repositories: "Repositorys", rules: "Regeln", observability: "Überwachung",
};

// The section groups, then the group's sections (small) when it has more than one.
function WorkspaceSettingsTabs({ section, onOpen }: {
  section: ProjectSettingsTab;
  onOpen: (section: ProjectSettingsTab) => void;
}) {
  const group = projectSettingsGroupOf(section);
  const locale = useLocale();
  return (
    <div className="workspace-settings__sections">
      <SegmentedTabs label={text(locale, "Workspace settings", "Workspace-Einstellungen")} idPrefix="workspace-group" panelId={group.sections.length > 1 ? undefined : `workspace-group-panel-${group.key}`} value={group.key}
        onChange={(key) => onOpen(PROJECT_SETTINGS_GROUPS.find((item) => item.key === key)?.sections[0] ?? "overview")}
        tabs={PROJECT_SETTINGS_GROUPS.map((item) => ({
          key: item.key, label: text(locale, item.label, groupNames[item.key] ?? item.label),
          testId: item.sections.length === 1 ? `workspace-section-${item.sections[0]}` : `workspace-group-${item.key}`,
        }))} />
      {group.sections.length > 1 ? (
        <SegmentedTabs size="small" label={text(locale, `${group.label} sections`, `Abschnitte für ${groupNames[group.key] ?? group.label}`)} idPrefix="workspace-section" panelId={`workspace-section-panel-${section}`} value={section}
          onChange={(key) => onOpen(key as ProjectSettingsTab)}
          tabs={group.sections.map((key) => ({ key, label: text(locale, projectSettingsSectionLabel(key), sectionNames[key]), testId: `workspace-section-${key}` }))} />
      ) : null}
    </div>
  );
}

// Keyed by the Workspace: the section, the link focus and every section's drafts belong to one Workspace only.
export function WorkspaceSettingsPage(props: WorkspaceSettingsPageProps) {
  return <WorkspaceSettings key={props.project.id} {...props} />;
}

// A Workspace's settings page: breadcrumb back to
// the list, the Workspace's sections as the one tab style (SegmentedTabs) and the active section.
// review: at most two rows that fit at 1280 — the section groups, then the group's sections (small) when it
// has more than one.
function WorkspaceSettings({ ctx, project, isAdmin, onBack }: WorkspaceSettingsPageProps) {
  // Null until a pending link was read, so a deep link does not first load the overview.
  const [requestedSection, setSection] = useState<ProjectSettingsTab | null>(null);
  const [focus, setFocus] = useState<WorkspaceSettingsFocus | null>(null);
  const panelRef = useRef<HTMLDivElement | null>(null);
  const focusPanel = useRef(false);
  const section = requestedSection ?? "overview";
  // A link from Work, Coding or chat Agents opens the requested section once (workspaceSettingsLink).
  useEffect(() => {
    const requested = takeWorkspaceSettingsRequest(project.id);
    setSection((requested && resolveProjectSettingsTab(requested.section)) || "overview");
    setFocus(requested?.focus ?? null);
    // A link to a section shows it: scroll the section into view once it has rendered.
    if (requested) window.setTimeout(() => panelRef.current?.scrollIntoView?.({ block: "start" }), 0);
  }, [project.id]);
  // The clicked link is gone with its section, so keyboard focus moves to the section it opened.
  useEffect(() => {
    if (!focusPanel.current) return;
    focusPanel.current = false;
    panelRef.current?.focus();
  }, [section]);

  // A link's focus is for its first visit only.
  const openSection = (next: ProjectSettingsTab) => {
    if (next !== section && !confirmSettingsChange()) return;
    setFocus(null);
    setSection(next);
  };
  const openFromContent = (next: ProjectSettingsTab) => {
    focusPanel.current = next !== section;
    openSection(next);
  };
  const group = projectSettingsGroupOf(section);
  const locale = useLocale();

  return (
    <div className="sk-page" data-testid="workspace-settings-page">
      <div className="sk-row">
        <button type="button" className="sk-crumb" data-testid="workspace-back" onClick={() => { if (confirmSettingsChange()) onBack(); }}>Workspaces /</button>
        <span className="sk-name">{project.name}</span>
      </div>
      <WorkspaceSettingsTabs section={section} onOpen={openSection} />
      <div ref={panelRef} className="project-settings-content" role="tabpanel" tabIndex={-1}
        id={group.sections.length > 1 ? `workspace-section-panel-${section}` : `workspace-group-panel-${group.key}`}
        aria-labelledby={group.sections.length > 1 ? `workspace-section-tab-${section}` : `workspace-group-tab-${group.key}`}>
        <PlatformSource section={section} isAdmin={isAdmin} />
        {requestedSection ? (
          <ProjectSettingsSectionContent ctx={ctx} project={project} section={section} isAdmin={isAdmin}
            onOpenSection={openFromContent} focus={focus} />
        ) : null}
      </div>
    </div>
  );
}
