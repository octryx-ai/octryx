// The state of "A new flow": the description, the drafted line, and making the flow from it.
import { useEffect, useState } from "react";

import { readJson } from "../../../features/api/chatApiClient";
import { type Block, type BlockKind, blocksPath, type Generated, generatePath, readGenerated, readKinds } from "./flowEditorModel";
import { failure, message, type Message } from "./flowText";
import { readWhenTypes, whenBody, type WhenType } from "./whenModel";
import { FLOWS_PATH, whenPath, whenTypesPath } from "./workFlowsModel";

const NEW_NAME = "New flow";
const NOT_DRAFTED = message("No flow could be drafted.", "Es konnte kein Flow entworfen werden.");
const NOT_MADE = message("The flow was not made.", "Der Flow wurde nicht erstellt.");
const WHEN_NOT_SET = message("The flow was made, but its start on a change was not set.",
  "Der Flow wurde erstellt, aber der Start bei einer Änderung wurde nicht gesetzt.");

export function useGenerateFlow(workspaceId: string, onMade: (flowId?: string) => void) {
  const [description, setDescription] = useState("");
  const [kinds, setKinds] = useState<BlockKind[]>([]);
  const [generated, setGenerated] = useState<Generated | null>(null);
  const [line, setLine] = useState<Block[] | null>(null);
  const [name, setName] = useState(NEW_NAME);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Message | null>(null);
  const [useSeat, setUseSeat] = useState(false);
  const [whenTypes, setWhenTypes] = useState<WhenType[]>([]);
  const [useWhen, setUseWhen] = useState(false);
  useEffect(() => {
    readJson(blocksPath).then((payload) => setKinds(readKinds(payload))).catch(() => setKinds([]));
    readJson(whenTypesPath(workspaceId)).then((payload) => setWhenTypes(readWhenTypes(payload))).catch(() => setWhenTypes([]));
  }, [workspaceId]);
  const draft = () => {
    setProblem(null);
    setBusy(true);
    readJson(generatePath, { method: "POST", body: JSON.stringify({ workspace_id: workspaceId, description, ...(useSeat ? { use_seat: true } : {}) }) })
      .then((payload) => {
        const answer = readGenerated(payload);
        setGenerated(answer);
        setUseWhen(false);
        setLine(answer.blocks.length ? answer.blocks : null);
      }).catch((error) => setProblem(failure(error, NOT_DRAFTED))).finally(() => setBusy(false));
  };
  const make = () => {
    setProblem(null);
    setBusy(true);
    readJson(FLOWS_PATH, { method: "POST", body: JSON.stringify({
      workspace_id: workspaceId, name, blocks: line ?? [], schedule: generated?.schedule ?? null,
    }) }).then(async (payload) => {
      const flowId = String((payload as { flow?: { id?: string } })?.flow?.id ?? "");
      const when = useWhen && flowId ? generated?.when ?? [] : [];
      setGenerated(null); setDescription(""); setLine(null); setName(NEW_NAME); onMade(flowId);
      // The proposed When arms only on the person's own tick, through the same check as the When card.
      if (when.length) {
        await readJson(whenPath(flowId), { method: "PUT", body: JSON.stringify(whenBody(when)) })
          .then(() => onMade(flowId)).catch((error) => setProblem(failure(error, WHEN_NOT_SET)));
      }
    }).catch((error) => setProblem(failure(error, NOT_MADE))).finally(() => setBusy(false));
  };
  const startEmpty = () => { setGenerated(null); setLine([]); };
  return {
    description, setDescription, kinds, generated, line, setLine, name, setName, busy, problem,
    useSeat, setUseSeat, whenTypes, useWhen, setUseWhen, draft, make, startEmpty,
  };
}

export type GenerateFlowState = ReturnType<typeof useGenerateFlow>;
