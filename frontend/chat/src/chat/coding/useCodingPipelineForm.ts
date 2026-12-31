// The pipeline drawer's form state: edits, the check before saving, and the save itself.
import { useState } from "react";

import { saveCodingPipeline } from "../work/workCodingApi";
import { hasJsonErrors } from "./codingGovernanceForm";
import { pipelineFormToPayload, type PipelineForm } from "./codingPipelineForm";

export function useCodingPipelineForm(initial: PipelineForm, onSaved: () => void) {
  const [form, setForm] = useState<PipelineForm>(initial);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const update = (patch: Partial<PipelineForm>) => setForm((current) => ({ ...current, ...patch }));
  const jsonInvalid = hasJsonErrors([
    [form.stages, "objectList"],
    [form.controls, "object"],
  ]);

  async function save() {
    if (!form.name.trim()) {
      setError("Give the pipeline a name.");
      return;
    }
    if (jsonInvalid) {
      setError("Fix the highlighted fields under Advanced (JSON) before saving.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await saveCodingPipeline(pipelineFormToPayload(form));
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save coding pipeline");
    } finally {
      setSaving(false);
    }
  }

  return { form, update, jsonInvalid, saving, error, save };
}
