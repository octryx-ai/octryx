// One tool event as a full card: status, badges, resume action, provenance, evidence, payload and outputs.

import { toolStatusLabel } from "./toolStatusLabel";
import type { ToolArtifact, ToolEvent } from "../chatThreadTypes";
import { extractEvidenceContract, extractToolProvenance, formatEvidenceContractBadge, formatProvenanceBadges } from "./traceToolEventValues";
import { ToolArtifacts } from "./messageBubbleToolArtifacts";
import { EvidenceContractSummary, ExecutionEventSummary } from "./toolEventSummaries";

type RetryFromToolEvent = (event: ToolEvent) => void | Promise<void>;

function ToolEvidenceBadge({ event }: { event: ToolEvent }) {
  const evidenceContract = extractEvidenceContract(event.result);
  const evidenceBadge = formatEvidenceContractBadge(evidenceContract);
  if (!evidenceBadge) return null;
  const passed = String(evidenceContract?.status || "").trim().toLowerCase() === "passed";
  return (
    <span
      className={`tool-card__evidence-badge ${
        passed
          ? "tool-card__evidence-badge--passed"
          : "tool-card__evidence-badge--failed"
      }`}
    >
      {evidenceBadge}
    </span>
  );
}

function ToolEventMeta({ event }: { event: ToolEvent }) {
  const provenance = extractToolProvenance(event.result);
  const provenanceBadges = provenance ? formatProvenanceBadges(provenance) : [];
  return (
    <div className="tool-card__meta">
      <span>{toolStatusLabel(event.status)}</span>
      {event.durationMs ? (
        <span>{event.durationMs} ms</span>
      ) : null}
      {event.artifacts?.length ? (
        <span>
          {event.artifacts.length} output
          {event.artifacts.length === 1 ? "" : "s"}
        </span>
      ) : null}
      {provenanceBadges.map((badge) => (
        <span key={badge} className="tool-card__provenance-badge">
          {badge}
        </span>
      ))}
      <ToolEvidenceBadge event={event} />
    </div>
  );
}

function ToolEventHeader({ event, onRetryFromToolEvent, actionsDisabled }: {
  event: ToolEvent;
  onRetryFromToolEvent?: RetryFromToolEvent;
  actionsDisabled: boolean;
}) {
  return (
    <summary className="tool-card__summary">
      <div>
        <div className="tool-card__name">{event.toolName}</div>
        <ToolEventMeta event={event} />
      </div>
      <div className="tool-card__summary-actions">
        {onRetryFromToolEvent && event.messageId ? (
          <button
            type="button"
            className="tool-card__action"
            disabled={actionsDisabled}
            onClick={(clickEvent) => {
              clickEvent.preventDefault();
              clickEvent.stopPropagation();
              void onRetryFromToolEvent(event);
            }}
          >
            Resume from here
          </button>
        ) : null}
        <span className="tool-card__toggle">Details</span>
      </div>
    </summary>
  );
}

function ToolEventProvenance({ event }: { event: ToolEvent }) {
  const provenance = extractToolProvenance(event.result);
  if (!provenance) {
    return null;
  }
  return (
    <section>
      <div className="tool-card__label">Provenance</div>
      <pre>{JSON.stringify(provenance, null, 2)}</pre>
    </section>
  );
}

export function ToolEventCard({ event, onRetryFromToolEvent, onPreviewArtifact, actionsDisabled }: {
  event: ToolEvent;
  onRetryFromToolEvent?: RetryFromToolEvent;
  onPreviewArtifact?: (artifact: ToolArtifact) => void;
  actionsDisabled: boolean;
}) {
  return (
    <details className="tool-card">
      <ToolEventHeader event={event} onRetryFromToolEvent={onRetryFromToolEvent} actionsDisabled={actionsDisabled} />
      <div className="tool-card__body">
        <ToolEventProvenance event={event} />
        <EvidenceContractSummary
          contract={extractEvidenceContract(event.result)}
        />
        <ExecutionEventSummary event={event} />
        <section>
          <div className="tool-card__label">Parameters</div>
          <pre>{JSON.stringify(event.parameters ?? {}, null, 2)}</pre>
        </section>
        <section>
          <div className="tool-card__label">Result</div>
          <pre>{JSON.stringify(event.result ?? {}, null, 2)}</pre>
        </section>
        {event.artifacts?.length ? (
          <section>
            <div className="tool-card__label">Outputs</div>
            <ToolArtifacts
              artifacts={event.artifacts}
              onPreviewArtifact={onPreviewArtifact}
            />
          </section>
        ) : null}
      </div>
    </details>
  );
}
