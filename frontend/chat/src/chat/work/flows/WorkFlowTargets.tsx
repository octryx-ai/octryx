// The places a Workspace's flows may post to. A channel is bound from inside the chat, never typed in here: whoever writes
// "@Octryx post briefs here" in it owns it, and a flow that posts only to their own channel is theirs to publish.
import { useState } from "react";

import { readJson } from "../../../features/api/chatApiClient";
import { ConfirmAction } from "./ConfirmAction";
import { FlowSection } from "./FlowSection";
import { bindHint, failure, message, say, useFlowText, type Message } from "./flowText";
import { postTargetPath, type PostTarget } from "./workFlowsModel";

const NOT_REMOVED = message("The channel was not removed.", "Der Kanal wurde nicht entfernt.");

export function WorkFlowTargets({ targets, onChanged }: { targets: PostTarget[]; onChanged: () => void }) {
  const { locale, t } = useFlowText();
  const [problem, setProblem] = useState<Message | null>(null);
  const [busy, setBusy] = useState(false);
  const remove = (target: PostTarget) => {
    if (busy || !target.mayRemove) return;
    setBusy(true);
    setProblem(null);
    readJson(postTargetPath(target.id), { method: "DELETE" }).then(onChanged)
      .catch((error) => setProblem(failure(error, NOT_REMOVED))).finally(() => setBusy(false));
  };
  return (
    <FlowSection title={t("Places to post", "Orte zum Posten")} testId="work-flows-targets"
      hint={targets.length ? t(`Channels: ${targets.length}`, `Kanäle: ${targets.length}`)
        : t("No channel takes briefs yet.", "Noch kein Kanal nimmt Briefings an.")}>
      {targets.length ? (
        <ul className="work-flows__targets">
          {targets.map((target) => (
            <li key={target.id} data-testid="work-flows-target">
              <strong>{target.name}</strong>
              <span>{target.own ? t("Yours", "Deiner") : t("Bound by a teammate", "Von einem Teammitglied verbunden")}
                {" · "}{t(`up to ${target.ceiling} data`, `Daten bis Stufe ${target.ceiling}`)}</span>
              {target.mayRemove ? (
                <ConfirmAction busy={busy} label={t("Remove", "Entfernen")} describe={t(`Remove ${target.name}`, `${target.name} entfernen`)}
                  question={t(`Remove “${target.name}”? Flows can no longer post there until the channel is bound again from the chat.`,
                    `„${target.name}“ entfernen? Flows können dort nicht mehr posten, bis der Kanal aus dem Chat erneut verbunden wird.`)}
                  confirm={t("Remove channel", "Kanal entfernen")} keep={t("Keep it", "Behalten")}
                  confirmTestId="work-flows-target-remove-confirm" onConfirm={() => remove(target)} />
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
      <p className="work-flows__hint">{bindHint(locale)}</p>
      {problem ? <p className="work-flows__problem" role="alert">{say(locale, problem)}</p> : null}
    </FlowSection>
  );
}
