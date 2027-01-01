import { useLocale } from "../../../i18n/index";
import type { ConnectorSecretRebind } from "../../secretRebind/useConnectorSecretRebind";
import { connectorFieldInputId } from "../../secretRebind/useConnectorSecretRebind";
import { AtlassianAuthFields } from "./AtlassianAuthFields";
import type { JiraFieldError, JiraSetupView } from "./jiraConnectorSetupModel";
import { ConnectorFieldGroup } from "./ConnectorFieldGroup";
import { groupTitle } from "./connectorFieldGroupsModel";
import { JiraProjectScopeFields } from "./JiraProjectScopeFields";
import "./connectorSetup.css";

type JiraConnectorSetupFieldsProps = {
  connector: any;
  draft: Record<string, string>;
  view: JiraSetupView;
  ctx: Record<string, unknown>;
  rebind: ConnectorSecretRebind;
  // After a save attempt every error shows; before, only errors about entered content.
  showAllErrors: boolean;
};

// The guided Jira form: the shared Atlassian sign-in and an explicit project scope.
export function JiraConnectorSetupFields({ connector, draft, view, ctx, rebind, showAllErrors }: JiraConnectorSetupFieldsProps) {
  const locale = useLocale();
  const { setConnectorField: setDraftField } = ctx as Record<string, any>;
  const toolName: string = connector.tool_name;
  const set = (field: string, value: string) => {
    setDraftField(toolName, field, value);
    rebind.fieldEdited(field);
  };
  const id = (field: string) => connectorFieldInputId(toolName, field);
  const shown = (field: string): JiraFieldError | null => {
    const error = view.errors[field];
    return error && (error.live || showAllErrors) ? error : null;
  };

  return (
    <>
      {(["connection", "authentication"] as const).map((part) => (
        <ConnectorFieldGroup key={part} group={part} title={groupTitle(part, locale)}>
          <div className="connector-card__fields">
            <AtlassianAuthFields product="jira" connector={connector} draft={draft} view={view.auth} set={set}
              rebind={rebind} showAllErrors={showAllErrors} part={part} />
          </div>
        </ConnectorFieldGroup>
      ))}
      <ConnectorFieldGroup group="scope" title={groupTitle("scope", locale)}>
        <JiraProjectScopeFields configured={Boolean(connector.configured)} draft={draft} view={view} set={set} id={id} shown={shown} />
      </ConnectorFieldGroup>
    </>
  );
}
