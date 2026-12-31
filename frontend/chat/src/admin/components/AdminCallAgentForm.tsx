// Call agent side panel form: name, channel, model, limits, Teams settings and instructions.
import { text, useLocale } from "../../i18n/index";
import { FormSection } from "../../layout/FormSection";
import type { RuntimeModelsResponse } from "./callAgentTypes";

export type CallAgentFormFields = {
  formName: string;
  setFormName: (value: string) => void;
  formChannelId: string;
  setFormChannelId: (value: string) => void;
  formLlmModel: string;
  setFormLlmModel: (value: string) => void;
  formMaxToolCalls: number;
  setFormMaxToolCalls: (value: number) => void;
  formThinkingMessage: string;
  setFormThinkingMessage: (value: string) => void;
  formSystemPrompt: string;
  setFormSystemPrompt: (value: string) => void;
};

type AdminCallAgentFormProps = {
  fields: CallAgentFormFields;
  isEditing: boolean;
  availableChannels: Array<{ id: string; name: string; plugin_id: string }>;
  runtimeModels: RuntimeModelsResponse | null;
};

// The runtime's models, or the built-in choices while none are known.
function CallAgentModelField({ value, onChange, isEditing, runtimeModels }: {
  value: string;
  onChange: (value: string) => void;
  isEditing: boolean;
  runtimeModels: RuntimeModelsResponse | null;
}) {
  const locale = useLocale();
  return (
    <label className="admin-panel__field">
      <span>{text(locale, "Model", "Modell")}</span>
      <select className="admin-panel__input" value={value}
        onChange={(e) => onChange(e.target.value)} disabled={!isEditing}>
        {runtimeModels && runtimeModels.models.length > 0 ? (
          runtimeModels.models.map((model) => (
            <option key={model.id} value={model.name}>
              {model.display_name} ({model.provider_name})
            </option>
          ))
        ) : (
          <>
            <option value="claude-sonnet-4-4">{text(locale, "Claude Sonnet 4 (default)", "Claude Sonnet 4 (Standard)")}</option>
            <option value="claude-opus-4-4">Claude Opus 4</option>
            <option value="gpt-4o">GPT-4o</option>
            <option value="gemini-2.0-flash">Gemini 2.0 Flash</option>
          </>
        )}
      </select>
    </label>
  );
}

export function AdminCallAgentForm({ fields, isEditing, availableChannels, runtimeModels }: AdminCallAgentFormProps) {
  const locale = useLocale();
  const {
    formName, setFormName, formChannelId, setFormChannelId, formLlmModel, setFormLlmModel,
    formMaxToolCalls, setFormMaxToolCalls,
    formThinkingMessage, setFormThinkingMessage, formSystemPrompt, setFormSystemPrompt,
  } = fields;
  return (
    <>
      <FormSection title={text(locale, "Call agent", "Anruf-Agent")}>
        <label className="admin-panel__field">
          <span>Name</span>
          <input className="admin-panel__input" type="text" value={formName}
            onChange={(e) => setFormName(e.target.value)} disabled={!isEditing} />
        </label>
        <label className="admin-panel__field">
          <span>{text(locale, "Channel (optional)", "Kanal (optional)")}</span>
          <select className="admin-panel__input" value={formChannelId}
            onChange={(e) => setFormChannelId(e.target.value)} disabled={!isEditing}>
            <option value="">{text(locale, "No channel (use for all calls)", "Kein Kanal (für alle Anrufe verwenden)")}</option>
            {availableChannels.map((ch) => (
              <option key={ch.id} value={ch.id}>
                {ch.name} ({ch.plugin_id})
              </option>
            ))}
          </select>
        </label>
        <CallAgentModelField value={formLlmModel} onChange={setFormLlmModel} isEditing={isEditing} runtimeModels={runtimeModels} />
        <label className="admin-panel__field">
          <span>{text(locale, "Max tool calls", "Maximale Tool-Aufrufe")}</span>
          <input className="admin-panel__input" type="number" min="1" max="20" value={formMaxToolCalls}
            onChange={(e) => setFormMaxToolCalls(parseInt(e.target.value) || 5)} disabled={!isEditing} />
        </label>
      </FormSection>
      <FormSection title="Microsoft Teams">
        <label className="admin-panel__field">
          <span>{text(locale, "Thinking message", "Wartemeldung")}</span>
          <input className="admin-panel__input" type="text" value={formThinkingMessage}
            onChange={(e) => setFormThinkingMessage(e.target.value)} disabled={!isEditing} />
        </label>
      </FormSection>
      <FormSection title={text(locale, "Instructions", "Anweisungen")}>
        <label className="admin-panel__field">
          <span>{text(locale, "System prompt", "System-Prompt")}</span>
          <textarea className="admin-panel__input" value={formSystemPrompt}
            onChange={(e) => setFormSystemPrompt(e.target.value)} disabled={!isEditing} rows={6} />
        </label>
      </FormSection>
    </>
  );
}
