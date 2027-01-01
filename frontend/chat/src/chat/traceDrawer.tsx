import type { ToolArtifact, ToolEvent } from "../chatThreadTypes";
import { useTraceDialogFocus } from "./traceDialogFocus";
import { TraceOutcome } from "./traceOutcome";
import { chronologicalToolEvents, stepTone, toolEventsOutcome } from "./traceOutcomeModel";
import { ToolEventList } from "./traceToolEventList";
import { normalizeTurnDiff, turnDiffBadgeTone } from "./traceTurnDiff";
import { TraceTurnDiffSection } from "./traceTurnDiffUi";
import { TraceWorkflowChecksPanel } from "./traceWorkflowChecksPanel";
import { TraceWorkflowRoutingPanel } from "./traceWorkflowRoutingPanel";

// The turn trace modal or a confirmation over the drawer handles its own keys; the artifact preview opened from a
// tool event must stay reachable with Tab.
const LAYERS = { over: '.admin-modal[role="dialog"], [role="alertdialog"]', tabOver: ".artifact-preview" };

function hasDiffProblem(turnDiff?: Record<string, unknown> | null) {
  const { commands, policyEvents } = normalizeTurnDiff(turnDiff);
  return commands.some((entry) => stepTone(entry.status) === "problem")
    || policyEvents.some((entry) => turnDiffBadgeTone(String(entry.action || "")) === "danger");
}

function TurnDiffSection({ turnDiff }: { turnDiff?: Record<string, unknown> | null }) {
  return (
    <details className="trace-drawer__section trace-drawer__section--diff" open={hasDiffProblem(turnDiff)}>
      <summary className="trace-disclosure__summary">
        <span className="trace-drawer__section-title">Execution diff</span>
      </summary>
      <div className="trace-drawer__section-copy">
        Commands, file changes, and policy events from the last run.
      </div>
      <TraceTurnDiffSection
        turnDiff={turnDiff}
        keyPrefix="trace-drawer"
      />
    </details>
  );
}

function ToolEventsSection({ events, onRetryFromToolEvent, onPreviewArtifact, actionsDisabled }: {
  events: ToolEvent[];
  onRetryFromToolEvent?: (event: ToolEvent) => void | Promise<void>;
  onPreviewArtifact?: (artifact: ToolArtifact) => void;
  actionsDisabled: boolean;
}) {
  return (
    <section className="trace-drawer__section">
      <div className="trace-drawer__section-header">
        <div className="trace-drawer__section-title">Tool events</div>
        <div className="trace-drawer__section-copy">
          Retry from a call or preview any attached artifact.
        </div>
      </div>
      {events.length ? (
        <ToolEventList
          events={events}
          compact
          onRetryFromToolEvent={onRetryFromToolEvent}
          onPreviewArtifact={onPreviewArtifact}
          actionsDisabled={actionsDisabled}
        />
      ) : (
        <div className="trace-empty">
          No tool calls yet for this chat.
        </div>
      )}
    </section>
  );
}

function DrawerHeader({ onClose }: { onClose: () => void }) {
  return (
    <div className="trace-drawer__header">
      <div className="trace-drawer__heading">
        <div className="trace-drawer__eyebrow">Last execution changes</div>
        <h3 className="trace-drawer__title">Execution trace</h3>
      </div>
      <button
        type="button"
        className="admin-panel__icon-btn"
        onClick={onClose}
        aria-label="Close execution trace"
      >
        <span aria-hidden="true">×</span>
      </button>
    </div>
  );
}

type TraceDrawerProps = {
  open: boolean;
  events: ToolEvent[];
  sessionId?: string | null;
  turnDiff?: Record<string, unknown> | null;
  routingResolution?: Record<string, unknown> | null;
  workflowContract?: Record<string, unknown> | null;
  onClose: () => void;
  onRetryFromToolEvent?: (event: ToolEvent) => void | Promise<void>;
  onPreviewArtifact?: (artifact: ToolArtifact) => void;
  actionsDisabled?: boolean;
  // Admins also see the workflow check results of this session.
  canInspectSetup?: boolean;
};

export function TraceDrawer({
  open,
  events,
  sessionId,
  turnDiff,
  routingResolution,
  workflowContract,
  onClose,
  onRetryFromToolEvent,
  onPreviewArtifact,
  actionsDisabled = false,
  canInspectSetup = false,
}: TraceDrawerProps) {
  const hasTurnDiff = Boolean(turnDiff);
  const orderedEvents = chronologicalToolEvents(events);
  const drawerRef = useTraceDialogFocus<HTMLElement>(open, onClose, LAYERS);
  return (
    <>
      <div
        className={`trace-backdrop ${open ? "trace-backdrop--visible" : ""}`}
        onClick={onClose}
      />
      <aside
        ref={drawerRef}
        tabIndex={-1}
        className={`trace-drawer ${open ? "trace-drawer--open" : ""}`}
        role={open ? "dialog" : undefined}
        aria-modal={open ? "true" : undefined}
        aria-hidden={!open}
        aria-label="Execution trace"
      >
        <DrawerHeader onClose={onClose} />
        <div className="trace-drawer__body">
          <TraceOutcome outcome={toolEventsOutcome(orderedEvents)} />
          {canInspectSetup ? <TraceWorkflowChecksPanel sessionId={sessionId} open={open} /> : null}
          {hasTurnDiff ? <TurnDiffSection turnDiff={turnDiff} /> : null}
          <ToolEventsSection events={orderedEvents} onRetryFromToolEvent={onRetryFromToolEvent}
            onPreviewArtifact={onPreviewArtifact} actionsDisabled={actionsDisabled} />
          <TraceWorkflowRoutingPanel
            resolution={routingResolution}
            workflowContract={workflowContract}
          />
        </div>
      </aside>
    </>
  );
}
