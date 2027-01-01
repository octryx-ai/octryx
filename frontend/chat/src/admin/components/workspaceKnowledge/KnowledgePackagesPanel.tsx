import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { useLocale } from "../../../i18n/index";
import { EmptyLine } from "../../../layout/EmptyLine";
import { KnowledgeNotice, LoadProblem } from "./KnowledgeNotice";
import { packagesCopy } from "./KnowledgePackagesCopy";
import { packageNotes, useLocalizedPackages } from "./KnowledgePackagesNotes";
import { PackageDetail, PackageResearchForm } from "./KnowledgePackagesParts";
import { packageButtonId } from "./packageListModel";
import { KnowledgePackagesTable } from "./KnowledgePackagesTable";
import { useKnowledgePackages } from "./useKnowledgePackages";
import { splitProducts } from "../../../features/workspaceKnowledge/workspaceKnowledgeRequest";
import { workspaceKnowledgeApi } from "../../../features/workspaceKnowledge/workspaceKnowledgeApi";
import "./knowledge-packages.css";

// Knowledge packages as a virtual worker builds them: an agent researches the sources, the author curates
// the catalog, commissions further research, and approves what is ingested.
export function KnowledgePackagesPanel({ workspaceId }: { workspaceId: string }) {
  const locale = useLocale();
  const copy = packagesCopy(locale);
  const state = useLocalizedPackages(useKnowledgePackages(workspaceId), locale);
  const { packages, loaded, load, selectedId, setSelectedId, topic, product, versions, busy, message, setMessage, run } = state;
  const detail = useRef<HTMLDivElement>(null);
  const [opened, setOpened] = useState(0);

  useEffect(() => {
    if (opened) detail.current?.focus?.();
  }, [opened]);

  const open = (id: string) => {
    if (id !== selectedId) setMessage(null);
    setSelectedId(id);
    setOpened((count) => count + 1);
  };
  const back = () => {
    const id = selectedId;
    setMessage(null);
    setSelectedId(null);
    if (id && typeof document !== "undefined") document.getElementById(packageButtonId(id))?.focus();
  };

  const research = async (event: FormEvent) => {
    event.preventDefault();
    if (!topic.trim()) return;
    const hint = splitProducts(product)[0] ?? null;
    const hintVersions = versions.split(",").map((item) => item.trim()).filter(Boolean);
    const found = await run("research", () => workspaceKnowledgeApi.researchPackage(workspaceId, {
      topic: topic.trim(), product: hint, versions: hintVersions.length ? hintVersions : null,
    }), packageNotes.researched);
    if (found) setOpened((count) => count + 1);
  };

  const selected = packages.find((item) => item.id === selectedId) ?? null;
  const loadFailed = message?.label === "load";

  return (
    <div className="admin-panel__stack knowledge-page">
      <PackageResearchForm state={state} onSubmit={(event) => void research(event)} />
      {message?.label === "research" ? <KnowledgeNotice notice={message} /> : null}

      {packages.length ? <KnowledgePackagesTable packages={packages} selectedId={selectedId} onOpen={open} /> : null}
      {message && loadFailed ? <LoadProblem notice={message} busy={busy !== null} onRetry={() => void load()} /> : null}
      {!loaded && !loadFailed ? <p className="admin-panel__hint" role="status">{copy.loading}</p> : null}
      {loaded && !packages.length ? <EmptyLine text={copy.empty} testId="packages-empty" /> : null}

      {selected ? (
        <div ref={detail} tabIndex={-1} role="region" aria-label={selected.title} className="phase20-sources__detail">
          <PackageDetail key={selected.id} state={state} workspaceId={workspaceId} selected={selected} onBack={back} />
        </div>
      ) : null}
    </div>
  );
}
