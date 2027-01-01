import { useCallback, useEffect, useState } from "react";
import { TableFrame } from "../../../foundry/TableFrame";
import { useLocale } from "../../../i18n/index";
import type { Locale } from "../../../i18n/index";
import { EmptyLine } from "../../../layout/EmptyLine";
import { AdvancedSection } from "../../../layout/FormSection";
import { describeUnknownValue, episodePolicyApi, episodePolicyPayload, episodePolicyView } from "./episodePolicy";
import type { EpisodeSettings } from "./episodePolicy";
import { episodeCopy, switchCopy } from "./KnowledgeEpisodeCopy";
import { KnowledgeNotice, LoadProblem } from "./KnowledgeNotice";
import "./knowledge-packages.css";

type Message = { error: boolean; text: (locale: Locale) => string };

// Whether sessions of this workspace may return what they learned as cited episodes. A switch takes effect at
// once; only a workspace admin or owner may change it, and keys this UI does not know stay as the server has them.
export function KnowledgeEpisodePolicyPanel({ workspaceId }: { workspaceId: string }) {
  const locale = useLocale();
  const copy = episodeCopy(locale);
  const [settings, setSettings] = useState<EpisodeSettings | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);

  const run = useCallback(async (action: () => Promise<EpisodeSettings>, note?: Message["text"]) => {
    setBusy(true);
    try {
      setSettings(await action());
      setMessage(note ? { error: false, text: note } : null);
    } catch (err) {
      const problem = err instanceof Error ? err.message : String(err);
      setMessage({ error: true, text: () => problem });
    } finally {
      setBusy(false);
    }
  }, []);
  const load = useCallback(() => run(() => episodePolicyApi.get(workspaceId)), [run, workspaceId]);

  useEffect(() => {
    void load();
  }, [load]);

  const notice = message ? { error: message.error, text: message.text(locale) } : null;
  if (!settings) {
    return notice ? <LoadProblem notice={notice} busy={busy} onRetry={() => void load()} />
      : <div className="admin-panel__hint" role="status">{copy.loading}</div>;
  }
  const view = episodePolicyView(settings);
  const toggle = (key: string, value: boolean) => {
    const row = view.switches.find((item) => item.key === key);
    void run(() => episodePolicyApi.put(workspaceId, episodePolicyPayload(settings, key, value)),
      (shown) => episodeCopy(shown).saved(row ? switchCopy(shown, row).label : key, value));
  };

  return (
    <div className="admin-panel__stack knowledge-page">
      {!view.publicOriginConfigured ? (
        <div className="phase20-sources__callout phase20-sources__callout--attention">{copy.noOrigin}</div>
      ) : null}
      {notice ? <KnowledgeNotice notice={notice} /> : null}
      <EpisodeSwitches view={view} busy={busy} toggle={toggle} />
      <UnknownPolicyKeys view={view} />
    </div>
  );
}

type PolicyView = ReturnType<typeof episodePolicyView>;

// The known switches, each taking effect at once, with who may change them.
function EpisodeSwitches({ view, busy, toggle }: {
  view: PolicyView;
  busy: boolean;
  toggle: (key: string, value: boolean) => void;
}) {
  const locale = useLocale();
  const copy = episodeCopy(locale);
  return (
    <div className="user-edit-panel__section">
      <div className="user-edit-panel__section-label">{copy.title}</div>
      <div className="admin-panel__stack admin-panel__stack--compact">
        {view.switches.map((row) => {
          const { label, explanation } = switchCopy(locale, row);
          return (
            <div key={row.key} className="admin-form-toggle-row" data-policy-key={row.key}>
              <div className="admin-form-toggle-copy">
                <span>{label}</span>
                <div className="admin-form-help">{explanation}</div>
              </div>
              <button
                type="button"
                className={`toggle-switch ${row.value ? "toggle-switch--on" : ""}`}
                role="switch"
                aria-checked={row.value}
                aria-label={label}
                disabled={busy || !view.mayAuthor}
                onClick={() => toggle(row.key, !row.value)}
              />
            </div>
          );
        })}
        {view.switches.length === 0 ? <EmptyLine text={copy.empty} testId="episodes-empty" /> : null}
        {!view.mayAuthor ? <p className="knowledge-page__text">{copy.rights}</p> : null}
      </div>
    </div>
  );
}

// Keys this UI does not know, shown read-only and kept as the server has them.
function UnknownPolicyKeys({ view }: { view: PolicyView }) {
  const copy = episodeCopy(useLocale());
  if (!view.unknown.length) return null;
  const shown = (value: unknown) => (value === null || value === undefined ? copy.notSet : describeUnknownValue(value));
  return (
    <AdvancedSection label={copy.other} testId="episodes-other-keys">
      <div className="admin-panel__table-wrap phase20-sources__stack">
        <TableFrame caption={copy.other} headings={[{ id: "key", label: copy.key }, { id: "value", label: copy.value }]}
          tableClass="admin-panel__table phase20-sources__table" hiddenClass="ds-visually-hidden">
          <tbody role="rowgroup">
            {view.unknown.map((row) => (
              <tr key={row.key} role="row" data-policy-key={row.key}>
                <td role="cell" data-label={copy.key}><code>{row.key}</code></td>
                <td role="cell" data-label={copy.value}><code>{shown(row.value)}</code></td>
              </tr>
            ))}
          </tbody>
        </TableFrame>
      </div>
      <p className="knowledge-page__text">{copy.kept}</p>
    </AdvancedSection>
  );
}
