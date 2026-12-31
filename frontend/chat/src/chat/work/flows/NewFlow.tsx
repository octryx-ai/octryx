// Work › Flows › New daily brief: the preset form. It asks only for connected sources, a schedule and who sees the
// brief first; the server checks the rest and its refusal shows as sent.
import { useState } from "react";

import { readJson } from "../../../features/api/chatApiClient";
import { localSources } from "./flowLabels";
import { FlowField, FlowSection } from "./FlowSection";
import { bindHint, failure, message, say, useFlowText, type Message } from "./flowText";
import { SchedulePicker } from "./SchedulePicker";
import {
  cronFromPicked, FLOWS_PATH, newPicked, readFlowOf, settingText, type FlowSource, type Picked, type PostTarget,
} from "./workFlowsModel";

const NEW_NAME = "Team daily";

type Draft = { name: string; postTo: string; chosen: string[]; picked: Picked; approval: boolean };

const newDraft = (): Draft => ({ name: NEW_NAME, postTo: "", chosen: [], picked: newPicked(), approval: true });

const flowRequest = (workspaceId: string, sources: FlowSource[], { name, postTo, chosen, picked, approval }: Draft) => ({
  workspace_id: workspaceId, name, template: "daily_brief", schedule: cronFromPicked(picked),
  params: {
    approval,
    sources: chosen.map((key, index) => ({
      step: `source_${index + 1}`, title: sources.find((source) => source.key === key)?.title ?? key, source: key,
    })),
    ...(postTo ? { post: { target: postTo } } : {}),
  },
});

function useNewFlow(workspaceId: string, sources: FlowSource[], onMade: (flowId?: string) => void) {
  const [draft, setDraft] = useState<Draft>(newDraft);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Message | null>(null);
  const update = (next: Partial<Draft>) => setDraft((current) => ({ ...current, ...next }));
  const toggleSource = (key: string) => setDraft((current) => ({
    ...current,
    chosen: current.chosen.includes(key) ? current.chosen.filter((item) => item !== key) : [...current.chosen, key],
  }));
  const make = () => {
    setProblem(null);
    setBusy(true);
    readJson(FLOWS_PATH, { method: "POST", body: JSON.stringify(flowRequest(workspaceId, sources, draft)) }).then((payload) => {
      // Made: the form starts over, so the next flow never inherits this one's choices.
      setDraft(newDraft());
      onMade(readFlowOf(payload)?.id);
    }).catch((error) => setProblem(failure(error, message("The flow was not made.", "Der Flow wurde nicht erstellt."))))
      .finally(() => setBusy(false));
  };
  return { draft, update, toggleSource, busy, problem, make };
}

export function NewFlow({ workspaceId, sources, targets, onMade }: {
  workspaceId: string; sources: FlowSource[]; targets: PostTarget[]; onMade: (flowId?: string) => void;
}) {
  const { locale, t } = useFlowText();
  const { draft, update, toggleSource, busy, problem, make } = useNewFlow(workspaceId, sources, onMade);
  const { name, postTo, chosen, picked, approval } = draft;
  if (!sources.length) {
    return (
      <p className="work-flows__hint" data-testid="work-flows-no-source">
        {t("No source is connected to this Workspace yet: a flow reads from a source, which a Workspace admin connects.",
          "Mit diesem Workspace ist noch keine Quelle verbunden: Ein Flow liest aus einer Quelle, die ein Workspace-Admin verbindet.")}
      </p>
    );
  }
  const unseen = Boolean(postTo) && !approval && chosen.some((key) => sources.find((source) => source.key === key)?.external);
  return (
    <FlowSection title={t("New daily brief", "Neues Tagesbriefing")} testId="work-flows-new" className="work-flows__new"
      hint={t("From a ready-made template", "Aus einer fertigen Vorlage")}>
      <FlowField label={t("Name", "Name")}>
        <input className="admin-panel__input" aria-label={t("Name", "Name")} value={name} onChange={(event) => update({ name: event.target.value })} />
      </FlowField>
      <SourceChoice sources={sources} chosen={chosen} onToggle={toggleSource} />
      <SchedulePicker picked={picked} onChange={(next) => update({ picked: next })} />
      <label className="admin-panel__checkbox"><input type="checkbox" checked={approval} onChange={() => update({ approval: !approval })} />{t("Ask me before it is used", "Mich fragen, bevor es verwendet wird")}</label>
      <PostTargetChoice targets={targets} postTo={postTo} onChange={(next) => update({ postTo: next })} />
      {!targets.length ? <p className="work-flows__hint">{bindHint(locale)}</p> : null}
      {unseen ? (
        <p className="work-flows__problem" data-testid="work-flows-needs-approval">
          {t("Customer content is seen by a person before it is posted: keep “Ask me before it is used”.",
            "Kundeninhalte sieht ein Mensch, bevor sie gepostet werden: Lass „Mich fragen, bevor es verwendet wird“ aktiviert.")}
        </p>
      ) : null}
      <button type="button" className="work-area__button work-area__button--primary" disabled={busy || !chosen.length || !name.trim() || unseen} onClick={make}>
        {t("Make the flow", "Flow erstellen")}
      </button>
      {!chosen.length ? <p className="work-flows__hint">{t("Choose at least one source.", "Wähle mindestens eine Quelle.")}</p> : null}
      {problem ? <p className="work-flows__problem" role="alert">{say(locale, problem)}</p> : null}
    </FlowSection>
  );
}

function SourceChoice({ sources, chosen, onToggle }: { sources: FlowSource[]; chosen: string[]; onToggle: (key: string) => void }) {
  const { locale, t } = useFlowText();
  return (
    <fieldset><legend>{t("Read from", "Lesen aus")}</legend>
      {localSources(sources, locale).map((source) => (
        <label key={source.key} className="admin-panel__checkbox"><input type="checkbox" checked={chosen.includes(source.key)}
          onChange={() => onToggle(source.key)} />
        {settingText(source)}</label>
      ))}
    </fieldset>
  );
}

function PostTargetChoice({ targets, postTo, onChange }: { targets: PostTarget[]; postTo: string; onChange: (id: string) => void }) {
  const { t } = useFlowText();
  return (
    <FlowField label={t("Post to", "Posten in")}>
      <select className="admin-users__toolbar-select" aria-label={t("Post to", "Posten in")} value={postTo} onChange={(event) => onChange(event.target.value)}>
        <option value="">{t("Only here in Octryx", "Nur hier in Octryx")}</option>
        {targets.map((target) => (
          <option key={target.id} value={target.id}>
            {target.name}{target.own ? "" : t(" (a teammate's: an admin approves)", " (von einem Teammitglied: ein Admin gibt frei)")}
          </option>
        ))}
      </select>
    </FlowField>
  );
}
