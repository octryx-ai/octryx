import { useState } from "react";
import type { FormEvent } from "react";
import { keepWorkspaceInUrl } from "../../../features/knowledge/knowledgeNavigation";
import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import { workspaceKnowledgeApi } from "../../../features/workspaceKnowledge/workspaceKnowledgeApi";
import { useLocale } from "../../../i18n/index";
import { FACT_LIMIT } from "./changesModel";
import type { AskedRange, ChangesAnswer } from "./changesModel";
import { changesScope, changesScopeNote } from "./changesScope";
import type { EnteredScope } from "./changesScope";
import { KnowledgeChangesForm } from "./KnowledgeChangesForm";
import { KnowledgeChangesGraphStatus } from "./KnowledgeChangesGraphStatus";
import { KnowledgeChangesResult } from "./KnowledgeChangesResult";
import { useGraphStatus, useWorkspaceProducts } from "./useKnowledgeChangesSources";
import "./changes.css";

/** One request of the panel: busy while it runs, its error shown, a success clears the error. */
async function busyCall(setBusy: (busy: boolean) => void, setError: (error: string | null) => void, task: () => Promise<void>) {
  setBusy(true);
  try {
    await task();
    setError(null);
  } catch (err) {
    setError(err instanceof Error ? err.message : String(err));
  } finally {
    setBusy(false);
  }
}

// "What changed from X to Y": typed, cited facts from the knowledge graph.
export function KnowledgeChangesPanel({ workspaceId }: { workspaceId: string }) {
  const locale = useLocale();
  const { openAdminTab } = useAdminNavigation();
  const { status, setStatus, loadStatus } = useGraphStatus(workspaceId);
  const { products, productsFailed } = useWorkspaceProducts(workspaceId);
  const [entered, setEntered] = useState<EnteredScope>({});
  const { product, from: fromVersion, to: toVersion } = changesScope(products ?? {}, entered);
  const [query, setQuery] = useState("");
  const [changesOnly, setChangesOnly] = useState(true);
  const [answer, setAnswer] = useState<ChangesAnswer | null>(null);
  const [requested, setRequested] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const enter = (next: EnteredScope) => setEntered((previous) => ({ ...previous, ...next }));
  const asked: AskedRange = { product: product.trim(), from: fromVersion.trim(), to: toVersion.trim(), topic: query.trim(), changesOnly };
  const complete = Boolean(asked.product && asked.to);
  const run = async (event: FormEvent) => {
    event.preventDefault();
    if (!complete) return;
    setAnswer(null);
    setRequested(null);
    // The answer names extraction that is still running, so its status is as fresh as the comparison.
    void loadStatus();
    await busyCall(setBusy, setError, async () => {
      const result = await workspaceKnowledgeApi.changes(workspaceId, {
        product: asked.product,
        from_version: asked.from || null,
        to_version: asked.to,
        query: asked.topic || null,
        limit: FACT_LIMIT,
        changes_only: asked.changesOnly,
      });
      setAnswer({ asked, result });
    });
  };

  const extract = (name: string, version: string) => busyCall(setBusy, setError, async () => {
    setStatus(await workspaceKnowledgeApi.extractGraph(workspaceId, name, version));
    setRequested(`${name} ${version}`);
  });

  return (
    <div className="knowledge-changes">
      <KnowledgeChangesForm fields={{ product, fromVersion, toVersion, query, changesOnly }} busy={busy} complete={complete}
        products={products ?? {}} note={changesScopeNote(locale, products, productsFailed, entered)}
        onOpenSources={() => { keepWorkspaceInUrl(workspaceId); openAdminTab("workspaceKnowledge"); }}
        setters={{ enter, setQuery, setChangesOnly }} onRun={(event) => void run(event)} />
      {error ? <div className="phase20-sources__callout phase20-sources__callout--problem" role="alert">{error}</div> : null}
      {answer ? (
        <KnowledgeChangesResult answer={answer} busy={busy} extractable={status?.extractable !== false}
          requested={requested === `${answer.asked.product} ${answer.asked.to}`} pendingRevisions={status?.pending_revisions}
          onExtract={() => void extract(answer.asked.product, answer.asked.to)} />
      ) : null}
      <KnowledgeChangesGraphStatus status={status} product={product} toVersion={toVersion} disabled={busy || !complete}
        requested={requested} onExtract={() => void extract(asked.product, asked.to)} onRefresh={() => void loadStatus()} />
    </div>
  );
}
