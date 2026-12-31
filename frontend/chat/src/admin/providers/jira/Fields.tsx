import { AtlassianAuthFields } from "../../components/connectorsTab/AtlassianAuthFields";
import type { LimitFieldsProps, SignInFieldsProps } from "../types";

export function SignInFields({ toolName: _toolName, ...props }: SignInFieldsProps) {
  return <AtlassianAuthFields product="jira" {...props} rebind={{ flow: null }} />;
}

export function LimitFields({ connector, draft, update }: LimitFieldsProps) {
  if (!connector.limit_fields?.includes("jira_allowed_projects")) return null;
  return (
    <label className="admin-form-field">
      <span className="admin-form-field__label">Allowed Jira project keys</span>
      <textarea
        className="admin-panel__input"
        rows={3}
        value={String(draft.issueProjects ?? "")}
        onChange={(event) => update({ issueProjects: event.target.value })}
        placeholder="Empty: the platform's projects apply"
      />
    </label>
  );
}
