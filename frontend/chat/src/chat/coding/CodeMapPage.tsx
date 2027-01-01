import { lazy, Suspense } from "react";
import { text, useLocale } from "../../i18n/index";
import { LoadingState } from "../../layout/LoadingState";
import { PageHeader } from "../../layout/PageHeader";

const CodeMap = lazy(async () => ({ default: (await import("./map/CodeMap")).CodeMap }));

export function RepositoryPeerLink({ workspaceId, to }: { workspaceId: string; to: "map" | "repositories" }) {
  const locale = useLocale();
  const params = new URLSearchParams({ area: "coding", coding_view: to, workspace_id: workspaceId });
  return <a className="admin-panel__action" href={"?" + params}>
    {to === "map" ? text(locale, "Code map", "Codekarte") : text(locale, "Repositories", "Repositorys")}
  </a>;
}

export function CodeMapPage({ workspaceId, embedded }: { workspaceId: string; embedded?: boolean }) {
  const title = text(useLocale(), "Code map", "Codekarte");
  const map = <Suspense fallback={<LoadingState label={title} />}>
    <CodeMap key={workspaceId} workspaceId={workspaceId} />
  </Suspense>;
  return embedded ? map : <section className="work-area__main repository-page" aria-label={title}>
    <PageHeader eyebrow="Coding" title={title} secondary={<RepositoryPeerLink workspaceId={workspaceId} to="repositories" />} />
    {map}
  </section>;
}
