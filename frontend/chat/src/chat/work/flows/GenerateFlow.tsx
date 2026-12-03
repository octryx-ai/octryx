// Work › Flows › A new flow: a person describes it and the server drafts a line of blocks (naming what no connected
// source covers), or starts from an empty line; the person builds the line, then makes the flow. Nothing is made before.
import { useEffect, useState } from "react";

import { readJson } from "../../chatApiClient";
import { BlockLine } from "./BlockLine";
import { SeatToggle } from "./SeatToggle";
import { type Block, type BlockKind, blocksPath, gapText, type Generated, generatePath, readGenerated, readKinds } from "./flowEditorModel";
import { readWhenTypes, whenBody, whenText, type WhenType } from "./whenModel";
import { FLOWS_PATH, scheduleText, whenPath, whenTypesPath } from "./workFlowsModel";

const NEW_NAME = "New flow";
const words = (error: { message?: string } | null | undefined, fallback: string) => error?.message || fallback;

export function GenerateFlow({ workspaceId, onMade }: { workspaceId: string; onMade: () => void }) {
  const [description, setDescription] = useState("");
  const [kinds, setKinds] = useState<BlockKind[]>([]);
  const [generated, setGenerated] = useState<Generated | null>(null);
  const [line, setLine] = useState<Block[] | null>(null);
  const [name, setName] = useState(NEW_NAME);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [useSeat, setUseSeat] = useState(false);
  const [whenTypes, setWhenTypes] = useState<WhenType[]>([]);
  const [useWhen, setUseWhen] = useState(false);
  useEffect(() => {
    readJson(blocksPath).then((payload) => setKinds(readKinds(payload))).catch(() => setKinds([]));
    readJson(whenTypesPath(workspaceId)).then((payload) => setWhenTypes(readWhenTypes(payload))).catch(() => setWhenTypes([]));
  }, [workspaceId]);
  const draft = () => {
    setProblem("");
    setBusy(true);
    readJson(generatePath, { method: "POST", body: JSON.stringify({ workspace_id: workspaceId, description, ...(useSeat ? { use_seat: true } : {}) }) })
      .then((payload) => {
        const answer = readGenerated(payload);
        setGenerated(answer);
        setUseWhen(false);
        setLine(answer.blocks.length ? answer.blocks : null);
      }).catch((error) => setProblem(words(error, "No flow could be drafted."))).finally(() => setBusy(false));
  };
  const make = () => {
    setProblem("");
    readJson(FLOWS_PATH, { method: "POST", body: JSON.stringify({
      workspace_id: workspaceId, name, blocks: line ?? [], schedule: generated?.schedule ?? null,
    }) }).then(async (payload) => {
      const flowId = String((payload as { flow?: { id?: string } })?.flow?.id ?? "");
      const when = useWhen && flowId ? generated?.when ?? [] : [];
      setGenerated(null); setDescription(""); setLine(null); setName(NEW_NAME); onMade();
      // The proposed When arms only on the person's own tick, through the same check as the When card.
      if (when.length) {
        await readJson(whenPath(flowId), { method: "PUT", body: JSON.stringify(whenBody(when)) })
          .then(onMade).catch((error) => setProblem(words(error, "The flow was made, but its start on a change was not set.")));
      }
    }).catch((error) => setProblem(words(error, "The flow was not made.")));
  };
  return (
    <section className="work-flows__new" aria-label="A new flow" data-testid="work-flows-generate">
      <h2>A new flow</h2>
      <textarea className="admin-panel__input" aria-label="What should the flow do?" rows={3} value={description}
        placeholder="Every morning: what happened, what is planned, who does what, problems, new customer requests"
        onChange={(event) => setDescription(event.target.value)} />
      <SeatToggle workspaceId={workspaceId} on={useSeat} onChange={setUseSeat} />
      <button type="button" className="work-area__button" disabled={busy || !description.trim()} onClick={draft}>
        {busy ? "Drafting…" : "Draft it from my words"}
      </button>
      <button type="button" className="work-area__button" data-testid="work-flows-start-empty" disabled={busy}
        onClick={() => { setGenerated(null); setLine([]); }}>
        Start with no blocks
      </button>
      {generated && !generated.valid ? (
        <p className="work-flows__problem">No line came out that Octryx can run: {generated.problem}</p>
      ) : null}
      {generated?.gaps.length ? (
        <ul className="work-flows__gaps" data-testid="work-flows-gaps" aria-label="Not possible yet">
          {generated.gaps.map((gap) => <li key={`${gap.need}-${gap.missing}`}>{gapText(gap)}</li>)}
        </ul>
      ) : null}
      {line ? (
        <div className="flow-editor" data-testid="work-flows-generated">
          <input className="admin-panel__input" aria-label="Name" value={name} onChange={(event) => setName(event.target.value)} />
          <span className="work-flows__hint">{scheduleText(generated?.schedule ?? null)}</span>
          {generated?.when.length ? (
            <label className="admin-panel__checkbox" data-testid="work-flows-proposed-when">
              <input type="checkbox" checked={useWhen} onChange={(event) => setUseWhen(event.target.checked)} />
              Also start it when: {generated.when.map((item) => whenText(item, whenTypes)).join("; ")}
            </label>
          ) : null}
          <BlockLine kinds={kinds} blocks={line} onChange={setLine} mayChange workspaceId={workspaceId} />
          <button type="button" className="work-area__button work-area__button--primary" disabled={!name.trim() || !line.length}
            onClick={make}>
            Make the flow
          </button>
        </div>
      ) : null}
      {problem ? <p className="work-flows__problem" role="alert">{problem}</p> : null}
    </section>
  );
}
