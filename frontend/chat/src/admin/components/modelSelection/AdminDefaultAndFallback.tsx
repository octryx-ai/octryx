import { useCallback, useEffect, useState } from "react";

import { text, useLocale } from "../../../i18n/index";
import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import { takeAdminSection } from "../../config/adminPageSection";
import "../modelCatalog/modelCatalog.css";
import { PlatformEngineCard } from "../../../features/engines/EngineCards";
import { LocalModelsCard } from "../localModels/LocalModelsCard";
import { ExplainTurn } from "./ExplainTurn";
import { PlatformOrder, SaveMessage, type Message } from "./PlatformOrder";
import { SeatGenerationCard } from "./SeatGenerationCard";
import { loadSelection, saveTasks } from "./modelSelectionApi";
import { readSelectionPage, selectionErrorText, taskPayload } from "./modelSelectionContract";
import type { SelectionModel, SelectionPage } from "./modelSelectionContract";
import "./modelSelection.css";
import { LoadingState } from "../../../layout/LoadingState";
import { SegmentedTabs } from "../../../layout/SegmentedTabs";

const TABS = [
  { id: "order", label: "Platform order", labelDe: "Plattformreihenfolge" },
  { id: "tasks", label: "Task models", labelDe: "Aufgabenmodelle" },
  { id: "engine", label: "Coding engine", labelDe: "Coding-Engine" },
  { id: "local", label: "Local models", labelDe: "Lokale Modelle" },
  { id: "explain", label: "Explain a turn", labelDe: "Anfrage erklären" },
] as const;
type TabId = (typeof TABS)[number]["id"];

// Runtime → Models → Default & fallback: one platform order, what happens when a
// model fails, the model of each background task and the default coding engine (Claude Code or Codex). Each tab saves
// only its own settings.
export function AdminDefaultAndFallback() {
  const locale = useLocale();
  const [page, setPage] = useState<SelectionPage | null>(null);
  const [loadError, setLoadError] = useState("");
  const [orderMessage, setOrderMessage] = useState<Message>(null);
  const [tab, setTab] = useState<TabId>(() => {
    const requested = takeAdminSection("modelOrder");
    return TABS.some((item) => item.id === requested) ? (requested as TabId) : "order";
  });

  const reload = useCallback(() => {
    loadSelection()
      .then((payload) => {
        setPage(readSelectionPage(payload));
        setLoadError("");
      })
      .catch(() => setLoadError("Default & fallback could not be loaded (platform admin role required)."));
  }, []);
  useEffect(reload, [reload]);
  const usesPage = tab === "order" || tab === "tasks";

  return (
    <div className="model-catalog" data-testid="default-and-fallback">
      <SegmentedTabs tabs={TABS.map((item) => ({ key: item.id, label: text(locale, item.label, item.labelDe) }))} value={tab}
        onChange={(key) => { setTab(key as TabId); setOrderMessage(null); }}
        label={text(locale, "Defaults views", "Ansichten der Standards")} idPrefix="selection" size="small" testId="selection-tabs" />
      {loadError && usesPage ? <p className="admin-panel__error" role="alert">{text(locale, loadError,
        "Standard und Ausweichmodelle konnten nicht geladen werden (Rolle „Plattform-Admin“ erforderlich).")}</p> : null}
      {!page && !loadError && usesPage ? <LoadingState label={text(locale, "the platform order", "Plattformreihenfolge")} /> : null}
      {page && tab === "order" ? (
        <PlatformOrder key={JSON.stringify(page.order.map((m) => m.key))} page={page} onSaved={setPage}
          message={orderMessage} setMessage={setOrderMessage} />
      ) : null}
      {page && tab === "tasks" ? <TaskModels page={page} onSaved={setPage} /> : null}
      {tab === "tasks" ? <SeatGenerationCard /> : null}
      {tab === "engine" ? <PlatformEngineCard /> : null}
      {tab === "local" ? <LocalModelsCard /> : null}
      {tab === "explain" ? <ExplainTurn /> : null}
    </div>
  );
}

function TaskModels({ page, onSaved }: { page: SelectionPage; onSaved: (page: SelectionPage) => void }) {
  const locale = useLocale();
  const initial = Object.fromEntries(page.tasks.map((task) => [task.key, task.modelKey ?? ""]));
  const [tasks, setTasks] = useState<Record<string, string>>(initial);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<Message>(null);
  const { openAdminTab } = useAdminNavigation();
  const platformDefault = page.order[0]?.displayName;
  // A task model is one of the platform order's models (it runs through that model's runtime).
  const ordered = page.order;
  const dirty = page.tasks.some((task) => (tasks[task.key] ?? "") !== (task.modelKey ?? ""));

  const save = async () => {
    setSaving(true);
    setMessage(null);
    try {
      onSaved(readSelectionPage(await saveTasks(taskPayload(tasks))));
      setMessage({ error: false, text: text(locale, "Saved: task models.", "Gespeichert: Aufgabenmodelle.") });
    } catch (failure) {
      setMessage({ error: true, text: selectionErrorText(failure, locale) });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="admin-panel__stack">
      <table className="admin-panel__table model-catalog__table" data-testid="task-models">
        <thead><tr><th>{text(locale, "Task", "Aufgabe")}</th><th>{text(locale, "Model", "Modell")}</th>
          <th>{text(locale, "Workspace overrides", "Workspace-Abweichungen")}</th></tr></thead>
        <tbody>
          {page.tasks.map((task) => (
            <TaskRow key={task.key} task={task} value={tasks[task.key] ?? ""} platformDefault={platformDefault} ordered={ordered}
              onChange={(value) => setTasks((current) => ({ ...current, [task.key]: value }))} />
          ))}
        </tbody>
      </table>
      <SaveMessage message={message} />
      <div className="model-catalog__row-group">
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="tasks-save"
          disabled={saving || !dirty} onClick={() => void save()}>
          {saving ? text(locale, "Saving…", "Wird gespeichert…") : text(locale, "Save task models", "Aufgabenmodelle speichern")}
        </button>
      </div>
      <div className="model-catalog__row-group">
        <button type="button" className="admin-panel__action-btn" onClick={() => openAdminTab("runtimePolicyLists")}>
          {text(locale, "Open policy lists", "Richtlinienlisten öffnen")}
        </button>
      </div>
    </div>
  );
}

// One background task with its model (one of the platform order's) and its Workspace overrides.
function TaskRow({ task, value, platformDefault, ordered, onChange }: {
  task: SelectionPage["tasks"][number]; value: string; platformDefault: string | undefined; ordered: SelectionModel[];
  onChange: (value: string) => void;
}) {
  const locale = useLocale();
  const standard = text(locale, "Platform default", "Plattformstandard");
  return (
    <tr>
      <td data-label={text(locale, "Task", "Aufgabe")}>{task.label}</td>
      <td data-label={text(locale, "Model", "Modell")}>
        <select className="admin-users__toolbar-select" aria-label={text(locale, `Model for ${task.label}`, `Modell für ${task.label}`)}
          value={value} data-testid={`task-model-${task.key}`}
          onChange={(event) => onChange(event.target.value)}>
          <option value="">{platformDefault ? `${standard} (${platformDefault})` : standard}</option>
          {ordered.map((model) => <option key={model.key} value={model.key}>{model.displayName}</option>)}
        </select>
      </td>
      <td data-label={text(locale, "Overrides", "Abweichungen")}>
        {task.workspaceOverrides
          ? `${task.workspaceOverrides} ${task.workspaceOverrides === 1 ? "Workspace" : "Workspaces"}`
          : <span className="model-catalog__off">{text(locale, "None", "Keine")}</span>}
      </td>
    </tr>
  );
}
