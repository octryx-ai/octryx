import { useEffect, useState } from "react";

import { readJson } from "../../../features/format/adminPanelHelpers";
import {
  GLOSSARY_FIELDS,
  emptyEntry,
  glossaryBody,
  glossaryPath,
  glossarySaveError,
  readGlossary,
  type GlossaryDraft,
} from "./glossaryModel";

function GlossaryEntryFields({ draft, onChange, onRemove }: {
  draft: GlossaryDraft;
  onChange: (patch: Partial<GlossaryDraft>) => void;
  onRemove: () => void;
}) {
  return (
    <fieldset className="admin-panel__field" data-testid="workspace-glossary-entry">
      <legend>{draft.term || "New term"}</legend>
      <input aria-label="Term" value={draft.term} onChange={(event) => onChange({ term: event.target.value })} />
      <input aria-label="Definition" value={draft.definition} placeholder="What it means"
        onChange={(event) => onChange({ definition: event.target.value })} />
      <input aria-label="Synonyms" value={draft.synonyms} placeholder="Synonyms"
        onChange={(event) => onChange({ synonyms: event.target.value })} />
      <input aria-label="Avoid" value={draft.avoid} placeholder="Words to avoid"
        onChange={(event) => onChange({ avoid: event.target.value })} />
      <div className="sk-row">
        <input aria-label="Source" value={draft.source} placeholder="Source (optional)"
          onChange={(event) => onChange({ source: event.target.value })} />
        <select aria-label="Field" value={draft.field} onChange={(event) => onChange({ field: event.target.value })}>
          {GLOSSARY_FIELDS.map((field) => <option key={field} value={field}>{field}</option>)}
        </select>
        <input aria-label="Value" value={draft.value} placeholder="Value"
          onChange={(event) => onChange({ value: event.target.value })} />
      </div>
      {draft.verified === false ? <p className="sk-hint">Not seen in this source's items yet: not used until it is.</p> : null}
      <button type="button" className="admin-panel__action-btn" onClick={onRemove}>
        Remove
      </button>
    </fieldset>
  );
}

// Workspace → Knowledge → "Glossary": the team's own words, their synonyms and the words to avoid. Flow generation
// and Spec Studio read it; a term mapped to a source's kind or status counts once that source's items carry the value.
export function WorkspaceGlossaryCard({ projectId }: { projectId: string }) {
  const [drafts, setDrafts] = useState<GlossaryDraft[] | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let current = true;
    setDrafts(null);
    readJson(glossaryPath(projectId)).then((payload) => { if (current) setDrafts(readGlossary(payload)); })
      .catch(() => { if (current) setProblem("The glossary could not be loaded."); });
    return () => { current = false; };
  }, [projectId]);

  if (!drafts) return problem ? <section className="admin-panel__card"><p className="sk-err" role="alert">{problem}</p></section> : null;

  const change = (index: number, patch: Partial<GlossaryDraft>) => {
    setDrafts(drafts.map((draft, at) => (at === index ? { ...draft, ...patch, verified: null } : draft)));
    setSaved(null);
  };
  const save = async () => {
    setBusy(true);
    setProblem(null);
    try {
      const payload = await readJson(glossaryPath(projectId), { method: "PUT", body: JSON.stringify(glossaryBody(drafts)) });
      setDrafts(readGlossary(payload));
      setSaved("Saved. New runs and flow generation use these words.");
    } catch (error) {
      setProblem(glossarySaveError(error));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="admin-panel__card" aria-label="Glossary" data-testid="workspace-glossary">
      <div className="admin-panel__section-header"><span>Glossary</span></div>
      <p className="sk-hint">
        The team's own words. Synonyms and words to avoid are comma separated. A term can mean one kind or status of a
        source; that is used only once the source's items have it.
      </p>
      {drafts.map((draft, index) => (
        <GlossaryEntryFields key={index} draft={draft} onChange={(patch) => change(index, patch)}
          onRemove={() => setDrafts(drafts.filter((_, at) => at !== index))} />
      ))}
      <div className="sk-row">
        <button type="button" className="admin-panel__action-btn" data-testid="workspace-glossary-add"
          onClick={() => setDrafts([...drafts, emptyEntry()])}>Add a term</button>
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={busy}
          data-testid="workspace-glossary-save" onClick={() => void save()}>{busy ? "Saving…" : "Save"}</button>
      </div>
      {problem ? <p className="sk-err" role="alert">{problem}</p> : null}
      {saved ? <p className="admin-panel__success" role="status">{saved}</p> : null}
    </section>
  );
}
