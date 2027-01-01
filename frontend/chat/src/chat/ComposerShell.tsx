import { ComposerNotices } from "./ComposerNotices";
import { ModelGatewayNotice } from "./modelGateway/ModelGatewayNotice";
import { useLocale } from "../i18n/index";
import { composerCopy, type ComposerCopy } from "./composer/composerCopy";
import { resumeNoticeText } from "./composer/composerNoticeCopy";
import { buildGroupedAgentOptions } from "./composerShellHelpers";
import { useChatLayoutMode } from "./responsive/useChatLayoutMode";
import type { ChatLayoutMode } from "./responsive/chatLayoutBreakpoints";
import type { ComposerShellProps } from "./composerShellTypes";
import { deriveChatAgentPresentation } from "./chatAgentGuidance";
import { roleChatNotice } from "./roles/myRoleModel";
import { useMyRole } from "./roles/useMyRole";
import { writePlanNotice } from "../features/approval/writePlanView";
import { ComposerAgentChip, ComposerEnhancements, ComposerFooter } from "./composerShellParts";
import { composerDragHandlers } from "./composerDragHandlers";

// Identity is shown whether or not the selection can be edited; the host passes the derived
// identity, and without it only the explicit selection or a matching session record is shown.
function shownAgentOf(props: ComposerShellProps) {
  return props.agentIdentity !== undefined
    ? props.agentIdentity
    : deriveChatAgentPresentation({
        guidance: null,
        selectedSession: props.selectedSession,
        routingOverridesEnabled: props.routingOverridesEnabled,
        selectedAgentId: props.selectedAgentId,
        agentOptions: props.chatAgentOptions,
        selectedAgentLabel: props.agentPillLabel,
      }).identity;
}

// The long desktop placeholder wraps to three lines on a phone and clips the
// single-row textarea, so narrow viewports get the short form.
function composerPlaceholderOf(selectedSessionIsArchived: boolean | undefined, layoutMode: ChatLayoutMode, copy: ComposerCopy) {
  if (selectedSessionIsArchived) return copy.placeholderArchived;
  return layoutMode === "phone" ? copy.placeholderShort : copy.placeholder;
}

function clearAgentSelection(props: ComposerShellProps) {
  props.setSelectedAgentId("");
  props.setSelectedAgentGroupId("");
  props.setRoutingOverridesEnabled(false);
  props.textareaRef.current?.focus();
}

// The agent and files of the message. Always mounted: it holds the file input, which must survive context changes.
function ComposerContext({ props }: { props: ComposerShellProps }) {
  const copy = composerCopy(useLocale());
  const groupedAgentOptions = buildGroupedAgentOptions(
    props.chatAgentOptions,
    props.atMention.query.toLowerCase(),
    copy.otherAgents,
  );
  const shownAgent = shownAgentOf(props);
  const clearSelectedAgent = () => clearAgentSelection(props);
  const hasContext = Boolean(shownAgent) || props.draftAttachments.length > 0 || props.uploadingAttachments;
  return (
    <div
      className={`composer__context${hasContext ? "" : " composer__context--empty"}`}
      role={hasContext ? "group" : undefined}
      aria-label={hasContext ? copy.context : undefined}
    >
      {shownAgent ? <ComposerAgentChip shownAgent={shownAgent} onClear={clearSelectedAgent} /> : null}
      <ComposerEnhancements props={props} groupedAgentOptions={groupedAgentOptions} />
    </div>
  );
}

export function ComposerShell(props: ComposerShellProps) {
  const { selectedSession, selectedSessionIsRunning, composerDisabled, textareaRef } = props;
  const layoutMode = useChatLayoutMode();
  const locale = useLocale();
  const copy = composerCopy(locale);
  // The chat's Workspace: the open thread's, else the one a new chat starts in.
  const chatWorkspaceId = selectedSession?.projectId || props.selectedProjectId;
  const chatWorkspaceName =
    selectedSession?.projectId && selectedSession.projectName ? selectedSession.projectName : props.projectPillLabel;
  const roleNotice = roleChatNotice(useMyRole(chatWorkspaceId), chatWorkspaceName);
  const resumeComposerCopy = resumeNoticeText(selectedSession?.resumeState, selectedSessionIsRunning, locale);
  return (
    <footer className="composer-shell">
      <div className="composer-shell__stack">
        <ModelGatewayNotice />
        <ComposerNotices
          editingMessage={props.editingMessage}
          onCancelEditMessage={props.onCancelEditMessage}
          resumeComposerCopy={resumeComposerCopy}
          generateTaskResult={props.generateTaskResult}
          setGenerateTaskResult={props.setGenerateTaskResult}
          agentNotice={props.agentNotice}
          roleNotice={roleNotice}
          planNotice={writePlanNotice(selectedSession?.writePlan)}
        />
        <div
          className={`composer ${props.composerDragActive ? "composer--drag-active" : ""}`}
          {...composerDragHandlers(composerDisabled, props.setComposerDragActive, props.uploadDraftFiles)}
        >
          <div className="composer__card">
            <ComposerContext props={props} />
            <div className="composer__input-region">
              <textarea
                ref={textareaRef}
                aria-label={copy.message}
                value={props.composerValue}
                rows={1}
                disabled={composerDisabled}
                placeholder={composerPlaceholderOf(props.selectedSessionIsArchived, layoutMode, copy)}
                onChange={(event) => props.handleComposerChange(event.target.value)}
                onKeyDown={props.handleComposerKeyDown}
              />
            </div>
            <ComposerFooter props={props} layoutMode={layoutMode} />
          </div>
        </div>
      </div>
    </footer>
  );
}
