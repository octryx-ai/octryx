// Work › Flows › A new flow: a person describes it and the server drafts a line of blocks (naming what no connected
// source covers), or starts from an empty line; the person builds the line, then makes the flow. Nothing is made before.
import { BlockLine } from "./BlockLine";
import { SeatToggle } from "./SeatToggle";
import { type Block, gapText, type Generated } from "./flowEditorModel";
import { localWhenTypes } from "./flowLabels";
import { FlowField, FlowSection } from "./FlowSection";
import { say, useFlowText } from "./flowText";
import { type GenerateFlowState, useGenerateFlow } from "./useGenerateFlow";
import { whenText } from "./whenModel";
import { scheduleText } from "./workFlowsModel";

function DescribeFlow({ flow, workspaceId }: { flow: GenerateFlowState; workspaceId: string }) {
  const { t } = useFlowText();
  const { description, setDescription, useSeat, setUseSeat, busy, draft, startEmpty } = flow;
  const question = t("What should the flow do?", "Was soll der Flow tun?");
  return (
    <>
      <FlowField label={question}>
        <textarea className="admin-panel__input" aria-label={question} rows={3} value={description}
          placeholder={t("Every morning: what happened, what is planned, who does what, problems, new customer requests",
            "Jeden Morgen: was passiert ist, was geplant ist, wer was macht, Probleme, neue Kundenanfragen")}
          onChange={(event) => setDescription(event.target.value)} />
      </FlowField>
      <SeatToggle workspaceId={workspaceId} on={useSeat} onChange={setUseSeat} />
      <div className="work-flows__actions">
        <button type="button" className="work-area__button work-area__button--primary" disabled={busy || !description.trim()} onClick={draft}>
          {busy ? t("Drafting…", "Wird entworfen…") : t("Draft it from my words", "Aus meinen Worten entwerfen")}
        </button>
        <button type="button" className="work-area__button" data-testid="work-flows-start-empty" disabled={busy}
          onClick={startEmpty}>
          {t("Start with no blocks", "Ohne Blöcke beginnen")}
        </button>
      </div>
    </>
  );
}

// What the draft could not cover.
function DraftProblems({ generated }: { generated: Generated }) {
  const { locale, t } = useFlowText();
  return (
    <>
      {!generated.valid ? (
        <p className="work-flows__problem">
          {t("No line came out that Octryx can run: ", "Es kam kein Ablauf heraus, den Octryx ausführen kann: ")}{generated.problem}
        </p>
      ) : null}
      {generated.gaps.length ? (
        <ul className="work-flows__gaps" data-testid="work-flows-gaps" aria-label={t("Not possible yet", "Noch nicht möglich")}>
          {generated.gaps.map((gap) => <li key={`${gap.need}-${gap.missing}`}>{gapText(gap, locale)}</li>)}
        </ul>
      ) : null}
    </>
  );
}

function GeneratedLine({ flow, line, workspaceId }: { flow: GenerateFlowState; line: Block[]; workspaceId: string }) {
  const { locale, t } = useFlowText();
  const { generated, name, setName, useWhen, setUseWhen, whenTypes, kinds, setLine, busy, make } = flow;
  return (
    <div className="flow-editor" data-testid="work-flows-generated">
      <FlowField label={t("Name", "Name")}>
        <input className="admin-panel__input" aria-label={t("Name", "Name")} value={name} onChange={(event) => setName(event.target.value)} />
      </FlowField>
      <span className="work-flows__hint">{scheduleText(generated?.schedule ?? null, locale)}</span>
      {generated?.when.length ? (
        <label className="admin-panel__checkbox" data-testid="work-flows-proposed-when">
          <input type="checkbox" checked={useWhen} onChange={(event) => setUseWhen(event.target.checked)} />
          {t("Also start it when: ", "Auch starten, wenn: ")}
          {generated.when.map((item) => whenText(item, localWhenTypes(whenTypes, locale), locale)).join("; ")}
        </label>
      ) : null}
      <BlockLine kinds={kinds} blocks={line} onChange={setLine} mayChange workspaceId={workspaceId} />
      <button type="button" className="work-area__button work-area__button--primary" disabled={busy || !name.trim() || !line.length}
        onClick={make}>
        {t("Make the flow", "Flow erstellen")}
      </button>
    </div>
  );
}

export function GenerateFlow({ workspaceId, onMade, suggested = false }: {
  workspaceId: string; onMade: (flowId?: string) => void; suggested?: boolean;
}) {
  const { locale, t } = useFlowText();
  const flow = useGenerateFlow(workspaceId, onMade);
  const { generated, line, problem } = flow;
  return (
    <FlowSection title={t("A new flow", "Neuer Flow")} testId="work-flows-generate" className="work-flows__new" suggested={suggested}
      hint={t("Describe it, or build it from blocks", "Beschreiben oder aus Blöcken bauen")}>
      <DescribeFlow flow={flow} workspaceId={workspaceId} />
      {generated ? <DraftProblems generated={generated} /> : null}
      {line ? <GeneratedLine flow={flow} line={line} workspaceId={workspaceId} /> : null}
      {problem ? <p className="work-flows__problem" role="alert">{say(locale, problem)}</p> : null}
    </FlowSection>
  );
}
