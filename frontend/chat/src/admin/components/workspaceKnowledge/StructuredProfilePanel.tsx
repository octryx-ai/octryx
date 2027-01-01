// The Workspace's structured-graph profile: the instance default or its own document, edited as a form
// for the common lists or as JSON. The server validates with the loader the build uses; saving re-extracts.
import { useCallback, useEffect, useState } from "react";
import { useLocale } from "../../../i18n/index";
import type { Locale } from "../../../i18n/index";
import { KnowledgeNotice, LoadProblem } from "./KnowledgeNotice";
import { structuredProfileApi } from "./structuredGraphApi";
import type { StructuredProfileSettings } from "./structuredGraphApi";
import { documentProblem, profileCopy, ticketProblem } from "./StructuredProfileCopy";
import { ProfileFields, ProfileHistory } from "./StructuredProfileFields";
import type { ProfileEditor } from "./StructuredProfileFields";
import { applyForm, formatDocument, formOf, parseDocument } from "./structuredProfileModel";
import type { ProfileDocument, ProfileForm, ProfileTarget } from "./structuredProfileModel";
import "./knowledge-packages.css";

type MessageText = (locale: Locale) => string;
type Message = { error: boolean; text: MessageText } | null;

const failure = (err: unknown): Message => {
  const problem = err instanceof Error ? err.message : String(err);
  return { error: true, text: () => problem };
};

// The loaded settings, the JSON text and the form beside it, the last message and the busy flag.
function useStructuredProfile(workspaceId: string) {
  const [settings, setSettings] = useState<StructuredProfileSettings | null>(null);
  const [source, setSource] = useState("");
  const [form, setForm] = useState<ProfileForm | null>(null);
  const [message, setMessage] = useState<Message>(null);
  const [busy, setBusy] = useState(false);

  const show = useCallback((next: StructuredProfileSettings) => {
    setSettings(next);
    setSource(formatDocument(next.document));
    setForm(formOf(next.document));
  }, []);

  const load = useCallback(async () => {
    setBusy(true);
    try {
      show(await structuredProfileApi.get(workspaceId));
      setMessage(null);
    } catch (err) {
      setMessage(failure(err));
    } finally {
      setBusy(false);
    }
  }, [workspaceId, show]);

  useEffect(() => {
    void load();
  }, [load]);

  return { settings, source, setSource, form, setForm, message, setMessage, busy, setBusy, show, load };
}

type ProfileState = ReturnType<typeof useStructuredProfile>;

// Form and JSON edit the same document; validate and save send the parsed JSON (save asks first).
function profileEditor(workspaceId: string, state: ProfileState, locale: Locale): ProfileEditor {
  const { source, setSource, setForm, setMessage, setBusy, show } = state;
  const editForm = (next: ProfileForm) => {
    setForm(next);
    const parsed = parseDocument(source);
    if (!parsed.document) {
      setMessage({ error: true, text: (shown) => `${documentProblem(shown, source)} ${profileCopy(shown).fixJson}` });
      return;
    }
    const applied = applyForm(parsed.document, next);
    setSource(formatDocument(applied.document));
    setMessage(applied.error ? { error: true, text: (shown) => ticketProblem(shown, next.ticketPatterns) ?? "" } : null);
  };

  const editJson = (next: string) => {
    setSource(next);
    const parsed = parseDocument(next);
    if (parsed.document) setForm(formOf(parsed.document));
    setMessage(parsed.error ? { error: true, text: (shown) => documentProblem(shown, next) ?? "" } : null);
  };

  const run = async (action: () => Promise<MessageText>) => {
    setBusy(true);
    try {
      setMessage({ error: false, text: await action() });
    } catch (err) {
      setMessage(failure(err));
    } finally {
      setBusy(false);
    }
  };

  const withDocument = (action: (document: ProfileDocument) => Promise<MessageText>) => {
    const { document } = parseDocument(source);
    if (document) void run(() => action(document));
    else setMessage({ error: true, text: (shown) => documentProblem(shown, source) ?? "" });
  };

  const store = async (document: ProfileDocument | null, confirmation: string): Promise<MessageText> => {
    if (!window.confirm(confirmation)) return (shown) => profileCopy(shown).notSaved;
    const saved = await structuredProfileApi.save(workspaceId, document);
    show(saved);
    return (shown) => profileCopy(shown).saved(saved.profile_id, saved.build.state);
  };

  const copy = profileCopy(locale);
  return {
    editForm,
    editJson,
    validate: () => withDocument(async (document) => {
      const result = await structuredProfileApi.validate(workspaceId, document);
      return (shown) => profileCopy(shown).valid(result.profile_id);
    }),
    save: () => withDocument((document) => store(document, copy.confirmSave)),
    reset: () => void run(() => store(null, copy.confirmReset)),
  };
}

export function StructuredProfilePanel({ workspaceId, target = null }: { workspaceId: string; target?: ProfileTarget | null }) {
  const locale = useLocale();
  const copy = profileCopy(locale);
  const state = useStructuredProfile(workspaceId);
  const { settings, form, source, message, busy } = state;
  const notice = message ? { error: message.error, text: message.text(locale) } : null;

  if (!settings || !form) {
    return notice ? <LoadProblem notice={{ error: true, text: copy.loadFailed(notice.text) }} busy={busy} onRetry={() => void state.load()} />
      : <div className="admin-panel__hint" role="status">{copy.loading}</div>;
  }

  return (
    <section aria-label={copy.title} className="admin-panel__stack knowledge-page">
      <h3 className="knowledge-page__title">{copy.title}</h3>
      <p className="knowledge-page__text">{copy.source(settings)} {copy.intro}</p>
      {!settings.may_author ? <p className="knowledge-page__text" data-testid="profile-rights">{copy.rights}</p> : null}
      <ProfileFields settings={settings} form={form} source={source} busy={busy} target={target}
        editor={profileEditor(workspaceId, state, locale)} />
      {notice ? <KnowledgeNotice notice={notice} /> : null}
      {settings.history.length ? <ProfileHistory history={settings.history} /> : null}
    </section>
  );
}
