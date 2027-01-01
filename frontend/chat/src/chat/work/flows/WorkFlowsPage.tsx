// Work › Flows: the Workspace's flows first, then the ways to make one, its sources and its places to post. Each part
// below the list opens when it is needed; every refusal shows in the server's words.
import { useState } from "react";

import { FlowList, FlowLoadProblem } from "./FlowList";
import { FlowRow } from "./FlowRow";
import { say, useFlowText } from "./flowText";
import { GenerateFlow } from "./GenerateFlow";
import { NewFlow } from "./NewFlow";
import { useWorkspaceFlows } from "./useWorkspaceFlows";
import { WorkFlowBrief } from "./WorkFlowBrief";
import { briefAddress } from "./workFlowsModel";
import { WorkFlowSources } from "./WorkFlowSources";
import { WorkFlowTargets } from "./WorkFlowTargets";

export function WorkFlowsPage({ workspaceId, reloadKey }: { workspaceId: string; reloadKey?: string | number }) {
  const { locale, t } = useFlowText();
  const { flows, sources, sourcesReady, sourcesFailed, targets, problem, mayAuthor, load } = useWorkspaceFlows(workspaceId, reloadKey);
  const [open, setOpen] = useState(() => briefAddress(globalThis.location?.search ?? ""));
  const [madeId, setMadeId] = useState("");
  const made = (flowId?: string) => { setMadeId(flowId ?? ""); load(); };
  if (open) return <WorkFlowBrief flowId={open.flowId} runId={open.runId} onClose={() => setOpen(null)} />;
  const readable = sources.sources.filter((source) => source.bound && source.available && !source.builtIn);
  const nothingConnected = !sources.sources.some((source) => source.bound && !source.builtIn);
  return (
    <div className="work-flows" data-testid="work-flows">
      <FlowList key={`${workspaceId}:${madeId}`} flows={flows} problem={problem ? say(locale, problem) : ""} onReload={load}>
        {(flow) => <FlowRow key={flow.id} flow={flow} isNew={flow.id === madeId} workspaceId={workspaceId} onChanged={load}
          onOpen={(runId) => setOpen({ flowId: flow.id, runId })} />}
      </FlowList>
      {mayAuthor ? (
        <>
          <GenerateFlow key={`draft-${workspaceId}`} workspaceId={workspaceId} onMade={made} suggested={flows?.length === 0} />
          {sourcesFailed && !sources.sources.length ? (
            <FlowLoadProblem onReload={load} text={t("The sources could not be loaded, so no daily brief can be made yet.",
              "Die Quellen konnten nicht geladen werden, daher lässt sich noch kein Tagesbriefing erstellen.")} />
          ) : null}
          {sourcesReady ? <NewFlow key={workspaceId} workspaceId={workspaceId} sources={readable} targets={targets} onMade={made} /> : null}
        </>
      ) : (
        <p className="work-flows__hint" data-testid="work-flows-not-author">
          {t("You can see this Workspace's flows; making one is not open to you here.",
            "Du siehst die Flows dieses Workspace; erstellen kannst du hier keine.")}
        </p>
      )}
      <WorkFlowSources key={`sources-${workspaceId}`} sources={sources.sources} mayConnect={sources.mayConnect} workspaceId={workspaceId} onChanged={load}
        suggested={sources.mayConnect && nothingConnected} />
      <WorkFlowTargets key={`targets-${workspaceId}`} targets={targets} onChanged={load} />
    </div>
  );
}
