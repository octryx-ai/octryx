// Admin call agents tab: Workspace call agent table with a side panel to read, edit, test-run or delete.
import { text, useLocale } from "../../i18n/index";
import { DataTable } from "../../layout/DataTable";
import { EmptyLine } from "../../layout/EmptyLine";
import { SidePanel } from "../../layout/SidePanel";
import { WorkspaceScopeSelect } from "./WorkspaceScopeSelect";
import { AdminCallAgentForm } from "./AdminCallAgentForm";
import { callAgentErrorText } from "./callAgentText";
import type { CallAgentConfig } from "./callAgentTypes";
import { useCallAgentsTab, type CallAgentsTabState } from "./useCallAgentsTab";

type CallAgentsTabProps = {
  projects: Array<{ id: string; name: string }>;
};

export function AdminCallAgentsTab({ projects }: CallAgentsTabProps) {
  const locale = useLocale();
  const tab = useCallAgentsTab();
  const { selectedProjectId, setSelectedProjectId, configs, error } = tab.data;

  // Voice calls: the call agents of a Workspace as a table; a row or "New call agent" opens the
  // one side panel, where the agent is read, edited, test-run or deleted.
  return (
    <div className="admin-call-agents">
      <div className="admin-panel__section-header">
        <span>{text(locale, "Call agents (", "Anruf-Agenten (")}{configs.length})</span>
        {selectedProjectId ? (
          <button type="button" className="admin-panel__action-btn" onClick={tab.handleNewConfig} data-testid="call-agent-new">
            {text(locale, "New call agent", "Neuer Anruf-Agent")}
          </button>
        ) : null}
      </div>
      <WorkspaceScopeSelect projects={projects} value={selectedProjectId} onChange={setSelectedProjectId} />

      {error && !tab.panelOpen ? <p className="admin-panel__error" role="alert">{callAgentErrorText(locale, error)}</p> : null}

      {selectedProjectId ? (
        <CallAgentsTable tab={tab} />
      ) : (
        <EmptyLine text={text(locale, "Select a Workspace to manage its call agents.",
          "Wählen Sie einen Arbeitsbereich aus, um seine Anruf-Agenten zu verwalten.")} testId="call-agents-select-workspace" />
      )}

      {tab.panelOpen ? <CallAgentPanel tab={tab} /> : null}
    </div>
  );
}

function CallAgentsTable({ tab }: { tab: CallAgentsTabState }) {
  const locale = useLocale();
  const { configs, loading, selectedConfig } = tab.data;
  return (
    <DataTable<CallAgentConfig>
      label={text(locale, "Call agents", "Anruf-Agenten")}
      testId="call-agents-table"
      loading={loading && configs.length === 0}
      rows={configs}
      rowKey={(config) => config.id}
      selectedKey={selectedConfig?.id ?? null}
      onOpen={tab.handleSelectConfig}
      empty={{
        text: text(locale, "No call agents in this Workspace yet.", "Noch keine Anruf-Agenten in diesem Arbeitsbereich."),
        action: { label: text(locale, "New call agent", "Neuer Anruf-Agent"), onClick: tab.handleNewConfig },
      }}
      columns={[
        { key: "name", header: "Name", grow: true, render: (config) => config.name },
        { key: "model", header: text(locale, "Model", "Modell"), nowrap: true, render: (config) => config.llm_model },
        { key: "channel", header: text(locale, "Channel", "Kanal"), nowrap: true, render: (config) => tab.channelLabel(config.channel_id) },
      ]}
    />
  );
}

function CallAgentPanelFooter({ tab }: { tab: CallAgentsTabState }) {
  const locale = useLocale();
  const { selectedConfig } = tab.data;
  return tab.form.isEditing ? (
    <>
      <button type="button" className="admin-panel__action-btn" onClick={selectedConfig ? tab.cancelEdit : tab.closePanel}>
        {text(locale, "Cancel", "Abbrechen")}
      </button>
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" onClick={() => void tab.handleSave()}>
        {text(locale, "Save", "Speichern")}
      </button>
    </>
  ) : (
    <>
      <button type="button" className="admin-panel__danger-btn"
        onClick={() => selectedConfig && void tab.handleDelete(selectedConfig.id)}>
        {text(locale, "Delete", "Löschen")}
      </button>
      <button type="button" className="admin-panel__action-btn" onClick={() => void tab.handleTestRun()}>
        {text(locale, "Test run", "Testlauf")}
      </button>
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" onClick={() => tab.form.setIsEditing(true)}>
        {text(locale, "Edit", "Bearbeiten")}
      </button>
    </>
  );
}

function CallAgentPanel({ tab }: { tab: CallAgentsTabState }) {
  const locale = useLocale();
  const { selectedConfig, error, availableChannels, runtimeModels } = tab.data;
  return (
    <SidePanel
      title={selectedConfig ? selectedConfig.name : text(locale, "New call agent", "Neuer Anruf-Agent")}
      subtitle={text(locale, "Call agent", "Anruf-Agent")}
      onClose={tab.closePanel}
      testId="call-agent-panel"
      footer={<CallAgentPanelFooter tab={tab} />}
    >
      {error ? <p className="admin-panel__error" role="alert">{callAgentErrorText(locale, error)}</p> : null}
      <AdminCallAgentForm
        fields={tab.form}
        isEditing={tab.form.isEditing}
        availableChannels={availableChannels}
        runtimeModels={runtimeModels}
      />
    </SidePanel>
  );
}
