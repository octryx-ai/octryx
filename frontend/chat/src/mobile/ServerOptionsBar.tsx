// A chat on the Server: its model (the Workspace's models) and how long it thinks before answering.

import { useEffect, useState } from "react";
import { automaticText } from "../chat/composer/api";
import { text, useLocale, type Locale } from "../i18n/index";
import { loadWorkspaceChoices } from "./mobileApi";
import { defaultModelText, thinkingText } from "./mobileChatText";
import { readRuntimeChoices, THINKING_CHOICES, type RuntimeChoice } from "./mobileTurnOptions";
import { TurnDisclosure } from "./TurnDisclosure";

export type ServerOptions = { runtimeTargetId: string; thinkingLevel: string };

function useServerModels(projectId: string): RuntimeChoice[] {
  const [models, setModels] = useState<RuntimeChoice[]>([]);
  useEffect(() => {
    if (!projectId) return;
    let cancelled = false;
    loadWorkspaceChoices(projectId).then(
      (raw) => !cancelled && setModels(readRuntimeChoices(raw)),
      () => !cancelled && setModels([]),
    );
    return () => {
      cancelled = true;
    };
  }, [projectId]);
  return models;
}

// Only the automatic choice (value "") carries the platform's own words; a model's label stays as sent.
const choiceLabel = (choice: RuntimeChoice, locale: Locale) =>
  choice.value ? choice.label : automaticText(choice.label, locale);

export function ServerOptionsBar({
  projectId,
  options,
  onChange,
}: {
  projectId: string;
  options: ServerOptions;
  onChange: (patch: Partial<ServerOptions>) => void;
}) {
  const locale = useLocale();
  const models = useServerModels(projectId);
  const { runtimeTargetId, thinkingLevel } = options;
  const chosen = models.find((item) => item.value === runtimeTargetId);
  const model = chosen ? choiceLabel(chosen, locale) : runtimeTargetId || defaultModelText(locale);
  const thinking = THINKING_CHOICES.find((choice) => choice.id === thinkingLevel);
  return (
    <TurnDisclosure
      label={text(locale, "Options", "Optionen")}
      summary={[model, thinking && thinkingText(locale, thinking)].filter(Boolean).join(" · ")}
    >
      <div className="m-options" role="group" aria-label={text(locale, "Options for the Server", "Optionen für den Server")}>
        <select
          aria-label={text(locale, "Model", "Modell")}
          value={runtimeTargetId}
          onChange={(event) => onChange({ runtimeTargetId: event.target.value })}
        >
          {models.length === 0 && <option value="">{defaultModelText(locale)}</option>}
          {models.map((item) => (
            <option key={item.value || "automatic"} value={item.value} disabled={item.disabled}>
              {choiceLabel(item, locale)}
            </option>
          ))}
        </select>
        <select
          aria-label={text(locale, "Thinking", "Nachdenken")}
          value={thinkingLevel}
          onChange={(event) => onChange({ thinkingLevel: event.target.value })}
        >
          {THINKING_CHOICES.map((choice) => (
            <option key={choice.id} value={choice.id}>{thinkingText(locale, choice)}</option>
          ))}
        </select>
      </div>
    </TurnDisclosure>
  );
}
