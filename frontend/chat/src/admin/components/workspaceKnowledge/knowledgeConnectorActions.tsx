import { configOf } from "../../../features/workspaceKnowledge/connectorConfig";
import { connectorsApi } from "../../../features/workspaceKnowledge/connectorsApi";
import type { ConnectorConfig, SourceConnector } from "../../../features/workspaceKnowledge/connectorTypes";
import { sourceName } from "../../../features/workspaceKnowledge/sources/sourceState";
import { scopeRefusalText } from "./connectorScopeText";
import { REST_KIND } from "../../../features/workspaceKnowledge/rest/restSourceForm";
import { restRefusalOf } from "../../../features/workspaceKnowledge/rest/restSourceRefusals";
import { text } from "../../../i18n/index";
import type { Locale } from "../../../i18n/index";
import type { KnowledgeConnectorsState } from "./useKnowledgeConnectorsState";
import { requestErrorText } from "./sources/sourceErrorText";
import { reasonWords, runResultWords } from "./sources/sourceRunText";
import type { SourcesNoticeState } from "./sources/SourcesNotice";

type Words = SourcesNoticeState["words"];
type Act = (action: () => Promise<Words>) => Promise<boolean>;

export type SourcesUi = {
  locale: Locale;
  // The line above the list; null clears it.
  say: (notice: SourcesNoticeState | null) => void;
  // Whether this source's detail is open now, also after a long sync.
  isOpen: (connectorKey: string) => boolean;
};

function makeAct(s: KnowledgeConnectorsState, ui: SourcesUi): Act {
  return async (action) => {
    s.setBusy(true);
    try {
      ui.say({ words: await action() });
      s.setMessage(null);
      return true;
    } catch (err) {
      ui.say({ words: (err as { words?: Words } | null)?.words ?? ((locale) => requestErrorText(locale, err)) });
      s.setMessage(null);
      return false;
    } finally {
      s.setBusy(false);
    }
  };
}

// A confirmed change: the dialog shows a refusal in the chosen language, the notice above the list what happened.
async function confirmed(ui: SourcesUi, change: () => Promise<void>, done: Words) {
  try {
    await change();
  } catch (err) {
    throw new Error(requestErrorText(ui.locale, err));
  }
  ui.say({ words: done, done: true });
}

function makeSave(s: KnowledgeConnectorsState, workspaceId: string, act: Act) {
  return (connectorKey: string, config: ConnectorConfig) =>
    act(async () => {
      s.setScopeRefusal(null);
      s.setSaveRefusal(null);
      try {
        await connectorsApi.configure(workspaceId, connectorKey, config);
      } catch (err) {
        // A scope refusal (page-tree shape, or a space outside the allowlist) is also shown next to the scope.
        s.setScopeRefusal(scopeRefusalText(err));
        s.setSaveRefusal(err);
        // A REST source's refusal in words, never the field's technical name.
        if (config.kind !== REST_KIND) throw err;
        const refusal = restRefusalOf(err).text;
        const plain = { ...(err as object), field: null, message: refusal };
        const words: Words = (locale) => text(locale, `Not saved: ${refusal}`, `Nicht gespeichert: ${requestErrorText("de", plain)}`);
        throw Object.assign(new Error(refusal), { words });
      }
      s.setEditing(null);
      s.setAdding(false);
      await s.refresh();
      await s.showRun(connectorKey);
      return config.state === "paused"
        ? (locale) => text(locale, `Saved ${connectorKey} (paused).`, `${connectorKey} gespeichert (pausiert).`)
        : (locale) => text(locale, `Saved ${connectorKey}. Run it now to sync.`, `${connectorKey} gespeichert. Zum Synchronisieren jetzt ausführen.`);
    });
}

// Pause confirms in the page: its schedule stops until someone resumes it. Resume needs no confirm.
function makeToggle(s: KnowledgeConnectorsState, workspaceId: string, act: Act, ui: SourcesUi) {
  return (connector: SourceConnector) => {
    const key = connector.connector_key;
    const name = sourceName(connector);
    if (connector.state === "paused") {
      void act(async () => {
        await connectorsApi.configure(workspaceId, key, configOf(connector, "active"));
        await s.refresh();
        return (locale) => text(locale, `Resumed ${name}.`, `${name} fortgesetzt.`);
      });
      return;
    }
    ui.say(null);
    s.confirmAction.ask({
      title: text(ui.locale, `Pause source ${name}?`, `Quelle ${name} pausieren?`),
      body: <p>{text(ui.locale, "Its schedule stops until someone resumes it. Nothing it already synced is removed.",
        "Der Zeitplan ruht, bis jemand die Quelle fortsetzt. Bereits Synchronisiertes bleibt erhalten.")}</p>,
      confirmLabel: text(ui.locale, `Pause ${name}`, `${name} pausieren`), tone: "neutral",
      run: () => confirmed(ui, async () => {
        await connectorsApi.configure(workspaceId, key, configOf(connector, "paused"));
        s.setMessage(null);
        await s.refresh();
      }, (locale) => text(locale, `Source ${name} paused.`, `Quelle ${name} pausiert.`)),
      // Said by `confirmed`, whose notice follows a change of language.
      done: "",
    });
  };
}

function makeRemove(s: KnowledgeConnectorsState, workspaceId: string, ui: SourcesUi) {
  return (connector: SourceConnector) => {
    const key = connector.connector_key;
    const name = sourceName(connector);
    ui.say(null);
    s.confirmAction.ask({
      title: text(ui.locale, `Remove source ${name}?`, `Quelle ${name} entfernen?`),
      body: <p>{text(ui.locale, "Its schedule stops and its configuration and run history are removed. What it already synced stays in this Workspace.",
        "Der Zeitplan endet; Konfiguration und Laufhistorie werden entfernt. Bereits Synchronisiertes bleibt in diesem Workspace.")}</p>,
      confirmLabel: text(ui.locale, `Remove ${name}`, `${name} entfernen`),
      run: () => confirmed(ui, async () => {
        await connectorsApi.remove(workspaceId, key);
        if (s.editing?.connector_key === key) s.setEditing(null);
        if (s.releasesKey === key) s.setReleasesKey(null);
        if (s.selectedKey === key) {
          s.setSelectedKey(null);
          s.setLastRun(null);
        }
        s.setMessage(null);
        await s.refresh();
      }, (locale) => text(locale, `Source ${name} removed. What it already synced stays in this Workspace.`,
        `Quelle ${name} entfernt. Bereits Synchronisiertes bleibt in diesem Workspace.`)),
      done: "",
    });
  };
}

function makeRunNow(s: KnowledgeConnectorsState, workspaceId: string, act: Act, ui: SourcesUi) {
  return (connector: SourceConnector) => {
    const key = connector.connector_key;
    const name = sourceName(connector);
    const limit = connector.max_items_per_run;
    s.setRunningKey(key);
    s.setMessage(null);
    ui.say({ words: (locale) => text(locale, `Syncing ${name}… a sync reads at most ${limit} items.`,
      `${name} wird synchronisiert… Eine Synchronisierung liest höchstens ${limit} Elemente.`) });
    void act(async () => {
      try {
        const run = await connectorsApi.run(workspaceId, key);
        // A sync from the list keeps the list in view: only a detail that is still open reloads its run.
        if (ui.isOpen(key)) await s.showRun(key);
        return (locale) => {
          const reason = reasonWords(locale, run.reason);
          const result = `${name}: ${runResultWords(locale, run, connector.kind)}`;
          return reason ? `${result} ${reason.charAt(0).toUpperCase()}${reason.slice(1)}.` : result;
        };
      } finally {
        s.setRunningKey(null);
        await s.refresh().catch(() => undefined);
      }
    });
  };
}

// The panel's actions, built on every render from that render's state (as the inline closures were).
export function knowledgeConnectorActions(s: KnowledgeConnectorsState, workspaceId: string, ui: SourcesUi) {
  const act = makeAct(s, ui);
  // An open edit form of the same connector would send the old releases block back: it reopens on the saved one.
  const releasesSaved = async (connectorKey: string) => {
    const listed = await s.refresh().catch(() => null);
    if (listed) s.setEditing((current) => (current?.connector_key === connectorKey ? listed.find((item) => item.connector_key === connectorKey) ?? null : current));
  };
  return {
    show: (connector: SourceConnector) => {
      s.setMessage(null);
      // The run of the source shown before never stands under this one while its own loads.
      s.setLastRun(null);
      void s.showRun(connector.connector_key);
    },
    closeDetail: () => {
      s.setSelectedKey(null);
      s.setLastRun(null);
    },
    save: makeSave(s, workspaceId, act),
    toggle: makeToggle(s, workspaceId, act, ui),
    releasesSaved,
    remove: makeRemove(s, workspaceId, ui),
    runNow: makeRunNow(s, workspaceId, act, ui),
    closeForm: () => { s.setEditing(null); s.setAdding(false); s.setScopeRefusal(null); s.setSaveRefusal(null); },
    openAdd: () => { s.setEditing(null); s.setSelectedKey(null); s.setAdding(true); },
    edit: (connector: SourceConnector) => { s.setSelectedKey(null); s.setAdding(false); s.setEditing(connector); },
  };
}

export type KnowledgeConnectorActions = ReturnType<typeof knowledgeConnectorActions>;
