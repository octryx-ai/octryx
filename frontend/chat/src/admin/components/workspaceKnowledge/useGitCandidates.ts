import { useEffect, useState } from "react";
import { connectionRepositoriesApi } from "./connectionRepositoriesApi";
import { ConnectorRequestError } from "../../../features/workspaceKnowledge/connectorReasons";
import { CANDIDATES_DEBOUNCE_MS, URL_REFUSED_TEXT, candidatesQueryable } from "./gitConnectionModel";
import type { GitConnectionCandidate } from "./gitConnectionModel";

export type GitCandidates = { candidates: GitConnectionCandidate[]; urlRefused: string | null };

// The server's candidates for the URL, asked again (debounced) when it changes and parses; an unlinked source starts
// with the ones its listing carries. A 400 is an address of no known host (said at the URL field); any other failure
// (a reader's 403) leaves no candidates.
export function useGitCandidates(workspaceId: string | undefined, repositoryUrl: string, wanted: boolean,
  initial: GitConnectionCandidate[] = []): GitCandidates {
  const [state, setState] = useState<GitCandidates>({ candidates: initial, urlRefused: null });
  useEffect(() => {
    if (!workspaceId || !wanted) return undefined;
    if (!candidatesQueryable(repositoryUrl)) {
      setState({ candidates: [], urlRefused: null });
      return undefined;
    }
    let cancelled = false;
    const timer = setTimeout(() => {
      connectionRepositoriesApi.gitCandidates(workspaceId, repositoryUrl)
        .then((answer) => { if (!cancelled) setState({ candidates: answer.candidates ?? [], urlRefused: null }); })
        .catch((error: unknown) => {
          if (cancelled) return;
          const refused = error instanceof ConnectorRequestError && error.status === 400;
          setState({ candidates: [], urlRefused: refused ? URL_REFUSED_TEXT : null });
        });
    }, CANDIDATES_DEBOUNCE_MS);
    return () => { cancelled = true; clearTimeout(timer); };
  }, [workspaceId, repositoryUrl, wanted]);
  return state;
}
