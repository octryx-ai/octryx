// The flow editor's state: the opened line of blocks, saving its draft and publishing it, with what each step answered.
import { useEffect, useState } from "react";

import { readJson } from "../../../features/api/chatApiClient";
import { failure, message, type Message } from "./flowText";
import { type Block, type BlockKind, draftPath, editorPath, publishedWord, publishPath, readEditor } from "./flowEditorModel";

const NOT_OPENED = message("The flow could not be opened.", "Der Flow konnte nicht geöffnet werden.");
const DRAFT_SAVED = message("Draft saved: the flow still runs its published version.",
  "Entwurf gespeichert: Der Flow läuft weiterhin mit der veröffentlichten Version.");
const NOT_SAVED = message("The draft was not saved.", "Der Entwurf wurde nicht gespeichert.");
const NOT_PUBLISHED = message("The flow was not published.", "Der Flow wurde nicht veröffentlicht.");

export function useFlowEditor(flowId: string, onDone: () => void) {
  const [kinds, setKinds] = useState<BlockKind[]>([]);
  const [blocks, setBlocks] = useState<Block[] | null>(null);
  const [mayChange, setMayChange] = useState(false);
  const [note, setNote] = useState<Message | null>(null);
  const [problem, setProblem] = useState<Message | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    readJson(editorPath(flowId)).then((payload) => {
      const editor = readEditor(payload);
      setKinds(editor.kinds);
      setMayChange(editor.mayChange && editor.editable);
      setBlocks(editor.editable ? editor.draft ?? editor.blocks : null);
      if (editor.review) setNote(publishedWord("awaiting_review"));
    }).catch((error) => setProblem(failure(error, NOT_OPENED))).finally(() => setLoaded(true));
  }, [flowId]);
  const saveDraft = async () => {
    await readJson(draftPath(flowId), { method: "PUT", body: JSON.stringify({ blocks }) });
  };
  const run = async (step: () => Promise<void>) => {
    setProblem(null);
    setNote(null);
    setBusy(true);
    await step();
    setBusy(false);
  };
  const save = () => run(() => saveDraft().then(() => setNote(DRAFT_SAVED)).catch((error) => setProblem(failure(error, NOT_SAVED))));
  const publish = () => run(async () => {
    try {
      await saveDraft();
    } catch (error) {
      setProblem(failure(error as Error, NOT_SAVED));
      return;
    }
    try {
      const payload = await readJson(publishPath(flowId), { method: "POST" });
      setNote(publishedWord(String((payload as { state?: string })?.state ?? "")));
      onDone();
    } catch (error) {
      setProblem(failure(error as Error, NOT_PUBLISHED));
    }
  });
  return { kinds, blocks, setBlocks, mayChange, note, problem, loaded, busy, save, publish };
}
