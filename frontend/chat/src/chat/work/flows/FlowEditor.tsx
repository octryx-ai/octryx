// Work › Flows › Edit: the flow as a line of blocks from Start to Done. Its author or a Workspace admin adds, removes
// and reorders blocks and fills their fields, saves a draft beside the version that runs, then publishes it.
import { BlockLine } from "./BlockLine";
import { message, say, useFlowText } from "./flowText";
import { useFlowEditor } from "./useFlowEditor";
import { WhenCard } from "./WhenCard";
import { type When } from "./whenModel";

const ELSEWHERE = message("This flow was changed in Workflows; edit it there.", "Dieser Flow wurde in Workflows geändert; bearbeite ihn dort.");

export function FlowEditor({ flowId, workspaceId, onDone, when = [], loopThreshold = 3 }: {
  flowId: string; workspaceId: string; onDone: () => void; when?: When[]; loopThreshold?: number;
}) {
  const { locale, t } = useFlowText();
  const { kinds, blocks, setBlocks, mayChange, note, problem, loaded, busy, save, publish } = useFlowEditor(flowId, onDone);
  if (!loaded) return <p className="work-flows__hint">{t("Opening the flow…", "Flow wird geöffnet…")}</p>;
  if (blocks === null) {
    return <p className="work-flows__hint" data-testid="flow-editor-closed">{say(locale, problem ?? ELSEWHERE)}</p>;
  }
  return (
    <section className="flow-editor" aria-label={t("Edit the flow", "Flow bearbeiten")} data-testid="flow-editor" aria-busy={busy}>
      <BlockLine kinds={kinds} blocks={blocks} onChange={setBlocks} mayChange={mayChange} workspaceId={workspaceId}
        startsOnChange={when.length > 0}
        start={<WhenCard flowId={flowId} workspaceId={workspaceId} when={when} mayChange={mayChange} loopThreshold={loopThreshold} />} />
      {mayChange ? (
        <>
          <div className="work-flows__actions work-flows__actions--end">
            <button type="button" className="work-area__button" disabled={busy} onClick={() => void save()}>{t("Save draft", "Entwurf speichern")}</button>
            <button type="button" className="work-area__button work-area__button--primary" disabled={busy} onClick={() => void publish()}>{t("Publish", "Veröffentlichen")}</button>
          </div>
          <p className="work-flows__hint">{t("A draft changes nothing yet; Publish makes the next run use these blocks.",
            "Ein Entwurf ändert noch nichts; erst nach dem Veröffentlichen verwendet der nächste Lauf diese Blöcke.")}</p>
        </>
      ) : null}
      {note ? <p className="work-flows__note" role="status">{say(locale, note)}</p> : null}
      {problem ? <p className="work-flows__problem" role="alert">{say(locale, problem)}</p> : null}
    </section>
  );
}
