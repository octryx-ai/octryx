import { AtlassianAuthFields } from "../../components/connectorsTab/AtlassianAuthFields";
import { SPACE_RULE } from "../../components/connectorsTab/confluenceScopeModel";
import { KeyTagInput } from "../../components/keyTags/KeyTagInput";
import { splitKeys } from "../../components/keyTags/keyTagsModel";
import { WorkspaceConfluencePages } from "./WorkspaceConfluencePages";
import type { LimitFieldsProps, SignInFieldsProps } from "../types";

export function SignInFields({ toolName: _toolName, ...props }: SignInFieldsProps) {
  return <AtlassianAuthFields product="confluence" {...props} rebind={{ flow: null }} />;
}

export function LimitFields({ connector, projectId, readJson, draft, update }: LimitFieldsProps) {
  const name = connector.connector_name;
  const limitFields = connector.limit_fields || [];
  return (
    <>
      {limitFields.includes("confluence_allowed_spaces") ? (
        <div className="admin-form-field">
          <label htmlFor={`project-${name}-spaces`}>Allowed Confluence spaces</label>
          <KeyTagInput
            id={`project-${name}-spaces`}
            noun="space"
            keys={splitKeys(String(draft.confluenceSpaces ?? ""))}
            rule={SPACE_RULE}
            onChange={(keys) => update({ confluenceSpaces: keys.join("\n") })}
            placeholder="No space: the global spaces apply"
          />
        </div>
      ) : null}
      {limitFields.includes("confluence_allowed_pages") ? (
        <WorkspaceConfluencePages projectId={projectId} access={connector} draft={draft} readJson={readJson} update={update} />
      ) : null}
    </>
  );
}
