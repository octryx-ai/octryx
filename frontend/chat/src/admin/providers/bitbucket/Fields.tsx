import type { LimitFieldsProps } from "../types";

export function LimitFields({ connector, draft, update }: LimitFieldsProps) {
  if (!connector.limit_fields?.includes("bitbucket_allowed_repos")) return null;
  return (
    <label className="admin-form-field">
      <span className="admin-form-field__label">Allowed Bitbucket repositories</span>
      <textarea
        className="admin-panel__input"
        rows={4}
        value={String(draft.bitbucketRepos ?? "")}
        onChange={(event) => update({ bitbucketRepos: event.target.value })}
        placeholder="PROJECT/repository, one per line"
      />
    </label>
  );
}
