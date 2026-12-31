import { useLocale } from "../../../i18n/index";
import { ConfiguredConnectorGithubRepoForm } from "./ConfiguredConnectorGithubRepoForm";

type ConfiguredConnectorGithubPanelProps = {
  connector: any;
  ctx: Record<string, unknown>;
};

type GithubRepository = {
  full_name: string;
  private?: boolean;
  default_branch?: string;
  html_url?: string | null;
};

function GithubRepositoryList({ repositories }: { repositories: GithubRepository[] }) {
  const locale = useLocale();
  if (repositories.length === 0) {
    return (
      <div className="connector-card__health-empty">
        {locale === "de" ? "Noch keine GitHub-Repositories geladen." : "No GitHub repositories loaded yet."}
      </div>
    );
  }
  return (
    <div
      className="connector-card__tools-list"
      style={{ marginBottom: 12 }}
    >
      <div className="connector-card__health-empty">
        {locale === "de" ? "Geladen " : "Loaded "}{repositories.length}{locale === "de" ? " Repositories." : " repositories."}
      </div>
      {repositories.map((repo) => (
        <div key={repo.full_name} className="connector-tool">
          <span className="connector-tool__name">{repo.full_name}</span>
          <span className="connector-tool__desc">
            {repo.private ? "private" : "public"} · {repo.default_branch}
            {repo.html_url ? ` · ${repo.html_url}` : ""}
          </span>
        </div>
      ))}
    </div>
  );
}

export function ConfiguredConnectorGithubPanel({
  connector,
  ctx,
}: ConfiguredConnectorGithubPanelProps) {
  const locale = useLocale();
  const {
    githubConnectorRepoError,
    githubConnectorRepositories,
    githubConnectorRepositoriesLoading,
    handleLoadGithubConnectorRepositories,
  } = ctx as Record<string, any>;

  return (
    <div className="connector-card__tools">
      <div className="connector-card__tools-label">{locale === "de" ? "Verwaltete Repositories" : "Managed repositories"}</div>
      <div className="admin-inline-actions" style={{ marginBottom: 10 }}>
        <button
          type="button"
          className="admin-panel__action-btn"
          disabled={!connector.configured || githubConnectorRepositoriesLoading}
          onClick={() => void handleLoadGithubConnectorRepositories()}
        >
          {githubConnectorRepositoriesLoading
            ? "Loading…"
            : "Load repositories"}
        </button>
      </div>

      {githubConnectorRepoError ? (
        <div className="connector-card__test-result connector-card__test-result--fail">
          {githubConnectorRepoError}
        </div>
      ) : null}

      <GithubRepositoryList repositories={githubConnectorRepositories} />

      <ConfiguredConnectorGithubRepoForm connector={connector} ctx={ctx} />
    </div>
  );
}
