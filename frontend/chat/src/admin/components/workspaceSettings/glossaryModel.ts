// The Workspace's glossary (GET/PUT /api/v1/admin/workspaces/{id}/glossary; backend services/workspace_settings/glossary).
// Pure: no React. Words are typed comma separated and sent as lists.

export const GLOSSARY_FIELDS = ["kind", "status"] as const;
export type GlossaryDraft = {
  term: string;
  definition: string;
  synonyms: string;
  avoid: string;
  source: string;
  field: string;
  value: string;
  verified: boolean | null;
};

const record = (value: unknown): Record<string, unknown> =>
  value && typeof value === "object" ? (value as Record<string, unknown>) : {};
const text = (value: unknown) => (typeof value === "string" ? value : "");
const words = (value: unknown) => (Array.isArray(value) ? value.filter((item) => typeof item === "string") : []);

export const glossaryPath = (projectId: string) => `/api/v1/admin/workspaces/${encodeURIComponent(projectId)}/glossary`;

export const emptyEntry = (): GlossaryDraft =>
  ({ term: "", definition: "", synonyms: "", avoid: "", source: "", field: "kind", value: "", verified: null });

export function readGlossary(payload: unknown): GlossaryDraft[] {
  const entries = record(payload).entries;
  return (Array.isArray(entries) ? entries : []).map((raw) => {
    const entry = record(raw);
    const mapped = record(entry.maps_to);
    return { term: text(entry.term), definition: text(entry.definition), synonyms: words(entry.synonyms).join(", "),
      avoid: words(entry.avoid).join(", "), source: text(mapped.source), field: text(mapped.field) || "kind",
      value: text(mapped.value), verified: entry.maps_to ? mapped.verified === true : null };
  });
}

const list = (value: string) => value.split(",").map((word) => word.trim()).filter(Boolean);

/** The PUT body: empty rows are left out; a half-filled mapping is sent as it is, so the server names it. */
export function glossaryBody(drafts: GlossaryDraft[]): { entries: Record<string, unknown>[] } {
  return {
    entries: drafts.filter((draft) => draft.term.trim()).map((draft) => ({
      term: draft.term.trim(), definition: draft.definition.trim(), synonyms: list(draft.synonyms),
      avoid: list(draft.avoid),
      ...(draft.source.trim() || draft.value.trim()
        ? { maps_to: { source: draft.source.trim(), field: draft.field, value: draft.value.trim() } } : {}),
    })),
  };
}

export function glossarySaveError(error: unknown): string {
  const { status, message } = (error ?? {}) as { status?: number; message?: string };
  if (status === 403) return "Only the Workspace's admins and owners change the glossary.";
  if (status === 422 && message) return message;
  return "The glossary could not be saved. Try again.";
}
