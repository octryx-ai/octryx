import { githubConnectorRepositoryActions } from "../../hooks/githubConnectorRepositoryActions";
import type { ProviderModel } from "../types";

const github: ProviderModel = { key: "github", repositoryActions: githubConnectorRepositoryActions };

export default github;
