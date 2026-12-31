import type { SessionPullRequest, ThreadCodeIntelligenceStats, ThreadUsageStats } from "../../chatUsageTypes";
import { StatsPopover } from "../StatsPopover";
import {
  ContinueIcon,
  ErrorIcon,
  ExportIcon,
  FolderIcon,
  StatsIcon,
  ThemeIcon,
  TraceIcon,
} from "../ChatShellIcons";
import { useLocale } from "../../i18n/index";
import type { ChatLayoutMode } from "../responsive/chatLayoutBreakpoints";
import { TranscriptIcon } from "../transcripts/TranscriptButton";
import { headerCopy, type HeaderCopy } from "./headerText";
import type { SessionPoolItem } from "./useSessionPool";
import { buildExportItems, buildHandOverItems, buildLessonsItems, renderSessionMenus } from "./workspaceHeaderMenus";
import {
  WorkspaceHeaderOverflowMenu,
  type WorkspaceHeaderMenuItem,
} from "./WorkspaceHeaderOverflowMenu";

export type WorkspaceHeaderActionsProps = {
  layoutMode: ChatLayoutMode;
  hasSelectedSession: boolean;
  taskError: string;
  taskErrorSummary: string;
  taskErrorOpen: boolean;
  setTaskErrorOpen: (value: boolean | ((value: boolean) => boolean)) => void;
  selectedSessionIsArchived?: boolean;
  selectedSessionIsRunning: boolean;
  onContinue: () => void;
  workspaceOpen: boolean;
  onToggleWorkspace: () => void;
  onExportEvidencePdf: () => void;
  onExportAnalysisJson: () => void;
  // The holder's "Put into the session pool"; null without an open session.
  poolItem?: SessionPoolItem | null;
  // "Propose lessons from this session"; null without an open session of a Workspace.
  lessonsItem?: SessionPoolItem | null;
  chatTheme: "dark" | "light";
  setChatTheme: (
    value: "dark" | "light" | ((value: "dark" | "light") => "dark" | "light"),
  ) => void;
  statsOpen: boolean;
  setStatsOpen: (value: boolean | ((value: boolean) => boolean)) => void;
  stats: ThreadUsageStats | null;
  codeIntelligence: ThreadCodeIntelligenceStats | null;
  pullRequests: SessionPullRequest[];
  traceEventCount: number;
  onOpenTrace: () => void;
  // Opens the session's full transcript; null when none is stored or readable (then no entry is shown).
  onOpenTranscript?: (() => void) | null;
};
type Props = WorkspaceHeaderActionsProps;

function renderErrorAction({
  taskError,
  taskErrorSummary,
  taskErrorOpen,
  setTaskErrorOpen,
  selectedSessionIsArchived,
  selectedSessionIsRunning,
  onContinue,
}: Props, copy: HeaderCopy) {
  return taskError ? (
    <div className="stats-popover-shell">
      <button
        type="button"
        className="icon-action-button icon-action-button--error"
        aria-label={copy.showError}
        title={taskErrorSummary || copy.showError}
        data-tooltip={copy.showError}
        onClick={() => setTaskErrorOpen((value) => !value)}
      >
        <ErrorIcon />
      </button>
      {taskErrorOpen ? (
        <div className="stats-panel stats-panel--error">
          <div className="stats-panel__eyebrow">
            <span>{copy.actionFailed}</span>
          </div>
          <div className="stats-panel__error-summary">{taskErrorSummary}</div>
          <pre className="stats-panel__error-body">{taskError}</pre>
          {!selectedSessionIsArchived && !selectedSessionIsRunning ? (
            <button
              type="button"
              className="workspace__error-action"
              onClick={onContinue}
            >
              <ContinueIcon />
              <span>{copy.retry}</span>
            </button>
          ) : null}
        </div>
      ) : null}
    </div>
  ) : null;
}

// Desktop names the action next to its icon ("Trace 2"); on phones the count sits on the icon.
function renderTraceAction({ traceEventCount, onOpenTrace }: Props, labelled: boolean, copy: HeaderCopy) {
  return (
    <button
      type="button"
      className={`icon-action-button icon-action-button--trace${labelled ? " icon-action-button--labeled" : ""}`}
      aria-label={labelled ? `${copy.openTrace(traceEventCount)} · ${copy.trace} ${traceEventCount}` : copy.openTrace(traceEventCount)}
      data-tooltip={labelled ? undefined : copy.executionTrace}
      onClick={onOpenTrace}
    >
      <TraceIcon />
      {labelled ? <span>{copy.trace}</span> : null}{" "}
      <span className={labelled ? "icon-action-button__count" : undefined}>{traceEventCount}</span>
    </button>
  );
}

function buildPhoneOverflowItems(
  { workspaceOpen, onToggleWorkspace, onOpenTranscript = null, setStatsOpen, hasSelectedSession, statsOpen, chatTheme }: Props,
  exportItems: WorkspaceHeaderMenuItem[],
  copy: HeaderCopy,
  toggleTheme: () => void,
): WorkspaceHeaderMenuItem[] {
  return [
    {
      key: "workspace",
      label: copy.toggleFiles(workspaceOpen),
      icon: <FolderIcon />,
      onSelect: onToggleWorkspace,
      active: workspaceOpen,
    },
    ...exportItems,
    ...(onOpenTranscript
      ? [{ key: "transcript", label: copy.openTranscript, icon: <TranscriptIcon />, onSelect: onOpenTranscript }]
      : []),
    {
      key: "stats",
      label: copy.openStatistics,
      icon: <StatsIcon />,
      onSelect: () => setStatsOpen((value) => !value),
      disabled: !hasSelectedSession,
      active: statsOpen,
    },
    {
      key: "theme",
      label: copy.switchTheme(chatTheme),
      icon: <ThemeIcon theme={chatTheme} />,
      onSelect: toggleTheme,
    },
  ];
}

function renderFilesButton({ workspaceOpen, onToggleWorkspace }: Props, copy: HeaderCopy) {
  return (
    <button
      type="button"
      className={`icon-action-button icon-action-button--labeled${workspaceOpen ? " icon-action-button--active" : ""}`}
      aria-label={copy.toggleFiles(workspaceOpen)}
      aria-pressed={workspaceOpen}
      onClick={onToggleWorkspace}
    >
      <FolderIcon />
      <span>{copy.files}</span>
    </button>
  );
}

function renderStatsShell(
  { statsOpen, setStatsOpen, hasSelectedSession, stats, codeIntelligence, pullRequests }: Props, copy: HeaderCopy,
) {
  return (
    <div className="stats-popover-shell">
      <button
        type="button"
        className={`icon-action-button icon-action-button--labeled${statsOpen ? " icon-action-button--active" : ""}`}
        aria-label={`${copy.usage} · ${copy.openStatistics}`}
        disabled={!hasSelectedSession}
        onClick={() => setStatsOpen((value) => !value)}
      >
        <StatsIcon />
        <span>{copy.usage}</span>
      </button>
      {statsOpen ? (
        <StatsPopover stats={stats} codeIntelligence={codeIntelligence} pullRequests={pullRequests} />
      ) : null}
    </div>
  );
}

function renderTranscriptButton(onOpenTranscript: (() => void) | null, copy: HeaderCopy) {
  return onOpenTranscript ? (
    <button
      type="button"
      className="icon-action-button icon-action-button--labeled"
      aria-label={copy.openTranscript}
      data-testid="header-transcript"
      onClick={onOpenTranscript}
    >
      <TranscriptIcon />
      <span>{copy.transcript}</span>
    </button>
  ) : null;
}

// The workspace header action cluster. On phone widths the secondary actions
// (working files, exports, theme, statistics) collapse behind an accessible
// overflow menu so the header keeps one compact row; the action-error control
// and the trace entry point stay inline at every width.
// Review (point 7): every icon names itself on hover and focus (data-tooltip, styled like the rail's), and the
// theme switch is the rail's alone; the header carries it only where the rail is hidden (compact and phone widths).
export function WorkspaceHeaderActions(props: WorkspaceHeaderActionsProps) {
  const { layoutMode, chatTheme, setChatTheme, statsOpen, stats, codeIntelligence, pullRequests, onOpenTranscript = null } =
    props;
  const copy = headerCopy(useLocale());
  const themeActionLabel = copy.switchTheme(chatTheme);
  const toggleTheme = () =>
    setChatTheme((current) => (current === "dark" ? "light" : "dark"));
  const errorAction = renderErrorAction(props, copy);
  const traceAction = (labelled: boolean) => renderTraceAction(props, labelled, copy);
  const exportItems = buildExportItems(props, copy);
  const handOverItems = buildHandOverItems(props.poolItem ?? null);
  const lessonsItems = buildLessonsItems(props.lessonsItem ?? null);

  if (layoutMode === "phone") {
    const overflowItems = buildPhoneOverflowItems(props, [...handOverItems, ...lessonsItems, ...exportItems], copy, toggleTheme);

    return (
      <div className="workspace__actions workspace__actions--compact">
        {errorAction}
        {traceAction(false)}
        <WorkspaceHeaderOverflowMenu items={overflowItems}>
          {statsOpen ? (
            <StatsPopover stats={stats} codeIntelligence={codeIntelligence} pullRequests={pullRequests} />
          ) : null}
        </WorkspaceHeaderOverflowMenu>
      </div>
    );
  }

  // Desktop: labelled actions instead of a row of bare icons; the two exports share one menu.
  return (
    <div className="workspace__actions">
      {errorAction}
      {renderFilesButton(props, copy)}
      {/* Same child position as the phone overflow menu, so an open menu stays open when the width changes. */}
      <WorkspaceHeaderOverflowMenu
        items={exportItems}
        trigger={{ label: copy.export, ariaLabel: copy.exportChat, icon: <ExportIcon /> }}
      />
      {renderSessionMenus(handOverItems, lessonsItems, copy)}
      {renderStatsShell(props, copy)}
      {layoutMode === "compact" ? (
        <button
          type="button"
          className="icon-action-button"
          aria-label={themeActionLabel}
          data-tooltip={themeActionLabel}
          onClick={toggleTheme}
        >
          <ThemeIcon theme={chatTheme} />
        </button>
      ) : null}
      <span className="workspace__actions-divider" aria-hidden="true" />
      {renderTranscriptButton(onOpenTranscript, copy)}
      {traceAction(true)}
    </div>
  );
}
