import { Suspense, lazy } from "react";

import { ArtifactPreviewDrawer } from "./ArtifactPreviewDrawer";

const TraceDrawer = lazy(async () => {
  const module = await import("./traceDrawer");
  return { default: module.TraceDrawer };
});

function asRecord(value: unknown): Record<string, unknown> | undefined {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    return undefined;
  }
  return value as Record<string, unknown>;
}

// What the open thread's context records for the trace: the turn's diff, its workflow routing and its contract.
function threadTraceRecords(threadContext: unknown) {
  const context = asRecord(threadContext);
  const analysis = asRecord(context?.request_analysis);
  return {
    turnDiff: asRecord(context?.turn_diff) ?? null,
    routingResolution:
      asRecord(analysis?.workflow_routing_policy_resolution) ?? null,
    workflowContract: asRecord(analysis?.workflow_contract) ?? null,
  };
}

type AppContainerOverlaysProps = any;

export function AppContainerOverlays({
  chatState,
  traceOpen,
  setTraceOpen,
  assistantRetryPromptByMessageId,
  handleRetryFromToolEvent,
  setPreviewArtifact,
  composerDisabled,
  previewArtifact,
  canInspectSetup = false,
}: AppContainerOverlaysProps) {
  const { turnDiff, routingResolution, workflowContract } = threadTraceRecords(
    chatState?.selectedThreadContext?.context,
  );
  return (
    <>
      <Suspense fallback={null}>
        <TraceDrawer
          open={traceOpen}
          events={chatState?.traceEvents ?? []}
          sessionId={chatState?.selectedSession?.id ?? null}
          turnDiff={turnDiff}
          routingResolution={routingResolution}
          workflowContract={workflowContract}
          onRetryFromToolEvent={(event: any) => {
            const prompt =
              (event.messageId
                ? assistantRetryPromptByMessageId.get(event.messageId)
                : null) || null;
            if (!prompt) {
              return;
            }
            void handleRetryFromToolEvent(event.id, prompt);
          }}
          onPreviewArtifact={setPreviewArtifact}
          actionsDisabled={composerDisabled}
          canInspectSetup={canInspectSetup}
          onClose={() => setTraceOpen(false)}
        />
      </Suspense>
      <ArtifactPreviewDrawer
        artifact={previewArtifact}
        onClose={() => setPreviewArtifact(null)}
      />
    </>
  );
}
