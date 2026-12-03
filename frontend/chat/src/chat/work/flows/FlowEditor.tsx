// Work › Flows › Edit: the flow as a line of blocks from Start to Done. Its author or a Workspace admin adds, removes
// and reorders blocks and fills their fields, saves a draft beside the version that runs, then publishes it.
import { useEffect, useState } from "react";

import { readJson } from "../../chatApiClient";
import { BlockLine } from "./BlockLine";
import { WhenCard } from "./WhenCard";
import { type When } from "./whenModel";
import { type Block, type BlockKind, draftPath, editorPath, publishedWord, publishPath, readEditor } from "./flowEditorModel";

const words = (error: { message?: string } | null | undefined, fallback: string) => error?.message || fallback;

export function FlowEditor({ flowId, workspaceId, onDone, when = [], loopThreshold = 3 }: {
  flowId: string; workspaceId: string; onDone: () => void; when?: When[]; loopThreshold?: number;
}) {
  const [kinds, setKinds] = useState<BlockKind[]>([]);
  const [blocks, setBlocks] = useState<Block[] | null>(null);
  const [mayChange, setMayChange] = useState(false);
  const [note, setNote] = useState("");
  const [problem, setProblem] = useState("");
  const [loaded, setLoaded] = useState(false);
  useEffect(() => {
    readJson(editorPath(flowId)).then((payload) => {
      const editor = readEditor(payload);
      setKinds(editor.kinds);
      setMayChange(editor.mayChange && editor.editable);
      setBlocks(editor.editable ? editor.draft ?? editor.blocks : null);
      if (editor.review) setNote(publishedWord("awaiting_review"));
    }).catch((error) => setProblem(words(error, "The flow could not be opened."))).finally(() => setLoaded(true));
  }, [flowId]);
  if (!loaded) return <p className="work-flows__hint">Opening the flow…</p>;
  if (blocks === null) {
    return <p className="work-flows__hint" data-testid="flow-editor-closed">{problem || "This flow was changed in Workflows; edit it there."}</p>;
  }
  const send = (path: string, init: RequestInit, done: (payload: unknown) => void, fallback: string) => {
    setProblem("");
    readJson(path, init).then(done).catch((error) => setProblem(words(error, fallback)));
  };
  const save = () => send(draftPath(flowId), { method: "PUT", body: JSON.stringify({ blocks }) },
    () => setNote("Draft saved: the flow still runs its published version."), "The draft was not saved.");
  const publish = () => send(draftPath(flowId), { method: "PUT", body: JSON.stringify({ blocks }) },
    () => send(publishPath(flowId), { method: "POST" }, (payload) => {
      setNote(publishedWord(String((payload as { state?: string })?.state ?? "")));
      onDone();
    }, "The flow was not published."), "The draft was not saved.");
  return (
    <section className="flow-editor" aria-label="Edit the flow" data-testid="flow-editor">
      <BlockLine kinds={kinds} blocks={blocks} onChange={setBlocks} mayChange={mayChange} workspaceId={workspaceId}
        startsOnChange={when.length > 0}
        start={<WhenCard flowId={flowId} workspaceId={workspaceId} when={when} mayChange={mayChange} loopThreshold={loopThreshold} />} />
      {mayChange ? (
        <div className="work-flows__actions">
          <button type="button" className="work-area__button" onClick={save}>Save draft</button>
          <button type="button" className="work-area__button work-area__button--primary" onClick={publish}>Publish</button>
        </div>
      ) : null}
      {note ? <p className="work-flows__hint" role="status">{note}</p> : null}
      {problem ? <p className="work-flows__problem" role="alert">{problem}</p> : null}
    </section>
  );
}
