import { useId } from "react";
import type { FormEvent } from "react";
import { useLocale } from "../../../i18n/index";
import { KnowledgeNotice } from "./KnowledgeNotice";
import { KnowledgePackageCatalog } from "./KnowledgePackageCatalog";
import { packagesCopy, packageWord, readinessText } from "./KnowledgePackagesCopy";
import { packageNotes } from "./KnowledgePackagesNotes";
import type { LocalizedPackages } from "./KnowledgePackagesNotes";
import { packageReadiness } from "./packageListModel";
import { webSearchApi, workspaceKnowledgeApi } from "../../../features/workspaceKnowledge/workspaceKnowledgeApi";
import type { CatalogEntry, KnowledgePackage } from "../../../features/workspaceKnowledge/workspaceKnowledgeTypes";

// "Let an agent research a package": topic, optional product and versions.
export function PackageResearchForm({ state, onSubmit }: { state: LocalizedPackages; onSubmit: (event: FormEvent) => void }) {
  const { topic, setTopic, product, setProduct, versions, setVersions, busy } = state;
  const copy = packagesCopy(useLocale()).research;
  const exampleId = useId();
  return (
    <form className="user-edit-panel__section knowledge-packages__form" onSubmit={onSubmit}>
      <div className="user-edit-panel__section-label knowledge-page__label">{copy.title}</div>
      {/* The browser names a missing topic on submit, so the button stays usable; the example wraps below the field
          instead of being cut off inside it. The pattern refuses a topic of spaces only. */}
      <label className="admin-panel__field"><span>{copy.topic}</span>
        <input className="admin-panel__input knowledge-packages__topic" value={topic} onChange={(event) => setTopic(event.target.value)}
          required pattern=".*\S.*" title={copy.topicMissing} aria-describedby={exampleId} />
      </label>
      <p id={exampleId} className="knowledge-page__text knowledge-page__small">{copy.topicExample}</p>
      <div className="phase20-sources__fields">
        <label className="admin-panel__field"><span>{copy.product}</span>
          <input className="admin-panel__input" value={product} onChange={(event) => setProduct(event.target.value)} />
        </label>
        <label className="admin-panel__field"><span>{copy.versions}</span>
          <input className="admin-panel__input" value={versions} onChange={(event) => setVersions(event.target.value)} />
        </label>
        <button type="submit" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={busy !== null}>
          {busy === "research" ? copy.running : copy.submit}
        </button>
      </div>
      <p className="knowledge-page__text">{copy.hint}</p>
    </form>
  );
}

function ResearchSummary({ selected }: { selected: KnowledgePackage }) {
  const copy = packagesCopy(useLocale()).detail;
  const rounds = selected.research.rounds ?? [];
  const last = rounds[rounds.length - 1];
  return (
    <p className="knowledge-page__text">
      {copy.rounds(rounds.length)}
      {last ? copy.queries((last.queries ?? []).join(" | ")) : ""}
      {last?.search_outcomes?.length ? copy.search(Array.from(new Set(last.search_outcomes)).join(", ")) : ""}
    </p>
  );
}

type DetailProps = { state: LocalizedPackages; workspaceId: string; selected: KnowledgePackage };

// What approval will do, and the approval itself: only accepted sources are ingested.
function ApprovalSection({ state, workspaceId, selected }: DetailProps) {
  const locale = useLocale();
  const copy = packagesCopy(locale).detail;
  const { busy, run, extractGraph, setExtractGraph } = state;
  return (
    <>
      <p className="knowledge-page__text">{readinessText(locale, selected)}</p>
      <div className="phase20-sources__actions">
        <label className="admin-panel__checkbox">
          <input type="checkbox" checked={extractGraph} onChange={(event) => setExtractGraph(event.target.checked)} />
          <span>{copy.extract}</span>
        </label>
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary"
          disabled={busy !== null || !packageReadiness(selected).canApprove}
          onClick={() => void run("approve", () => workspaceKnowledgeApi.approvePackage(workspaceId, selected.id, extractGraph),
            packageNotes.ingested)}>
          {busy === "approve" ? copy.ingesting : copy.approve}
        </button>
      </div>
    </>
  );
}

function FurtherResearch({ state, workspaceId, selected }: DetailProps) {
  const copy = packagesCopy(useLocale()).research;
  const { busy, run, instruction, setInstruction } = state;
  const researchMore = async () => {
    const added = await run("more", () => workspaceKnowledgeApi.researchMore(workspaceId, selected.id, instruction.trim()), packageNotes.added);
    if (added) setInstruction("");
  };
  return (
    <div className="knowledge-page__block">
      <div className="user-edit-panel__section-label knowledge-page__label">{copy.more}</div>
      <div className="phase20-sources__fields">
        <input className="admin-panel__input" value={instruction} onChange={(event) => setInstruction(event.target.value)}
          aria-label={copy.moreLabel} placeholder={copy.moreExample} />
        <button type="button" className="admin-panel__action-btn" disabled={busy !== null || instruction.trim().length < 3}
          onClick={() => void researchMore()}>
          {busy === "more" ? copy.running : copy.moreSubmit}
        </button>
      </div>
    </div>
  );
}

// The selected package: its research rounds, the catalog, further research and the approval.
export function PackageDetail({ state, workspaceId, selected, onBack }: DetailProps & { onBack: () => void }) {
  const locale = useLocale();
  const { busy, run, message } = state;
  const { id } = selected;
  const atEnd = message?.label === "approve" || message?.label === "more";
  const here = message && message.label !== "research" && message.label !== "load" ? message : null;
  return (
    <div className="user-edit-panel__section knowledge-page__block">
      <div className="phase20-sources__actions">
        <button type="button" className="admin-panel__action-btn" onClick={onBack}>{packagesCopy(locale).detail.back}</button>
      </div>
      <h3 className="knowledge-page__title">
        {selected.title}
        <span className="admin-panel__cell--muted"> · {selected.product} {selected.versions.join(", ")} · {packageWord(locale, selected.state)}</span>
      </h3>
      <ResearchSummary selected={selected} />
      {here && !atEnd ? <KnowledgeNotice notice={here} /> : null}

      <KnowledgePackageCatalog
        pkg={selected}
        busy={busy !== null}
        onTrustSource={(pattern) => void run("trust", async () => {
          await webSearchApi.put(workspaceId, {
            pattern, state: "trusted", scope: "workspace", products: [selected.product],
            reason: `Trusted from the catalog of ${selected.title}.`,
          });
          return workspaceKnowledgeApi.get(workspaceId, id);
        }, () => packageNotes.trusted(pattern, selected.product))}
        onDecide={(decisions) => void run("decide", () => workspaceKnowledgeApi.decide(workspaceId, id, decisions), packageNotes.held)}
        onAdd={(entry: CatalogEntry) => void run("add", () => workspaceKnowledgeApi.addDocument(workspaceId, id, entry))}
        onEdit={(documentId, entry) => run("edit", () => workspaceKnowledgeApi.editDocument(workspaceId, id, documentId, entry))}
        onRemove={(documentId) => void run("remove", () => workspaceKnowledgeApi.removeDocument(workspaceId, id, documentId))}
      />

      <FurtherResearch state={state} workspaceId={workspaceId} selected={selected} />
      {here && atEnd ? <KnowledgeNotice notice={here} /> : null}
      <ApprovalSection state={state} workspaceId={workspaceId} selected={selected} />
    </div>
  );
}
