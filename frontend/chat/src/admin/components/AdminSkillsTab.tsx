import { useEffect, useRef, useState, type Dispatch, type SetStateAction } from "react";
import { SegmentedTabs } from "../../layout/SegmentedTabs";

import { useAdminNavigation } from "../../features/navigation/adminNavigation";
import { AdminHeaderActions } from "../../features/navigation/AdminHeaderSlot";
import { useLocale } from "../../i18n/index";
import { ApprovalRuleBadge } from "./approvalRule/ApprovalRuleBadge";
import { useApprovalRule } from "./approvalRule/approvalRule";
import { SkillCatalogList } from "./skillCatalog/SkillCatalogList";
import { SkillCategoriesTab } from "./skillCatalog/SkillCategoriesTab";
import { SkillDetailPage } from "./skillCatalog/SkillDetailPage";
import { type DetailTab } from "./skillCatalog/useSkillDetail";
import { SkillEditorPage } from "./skillCatalog/SkillEditorPage";
import { SkillImportDrawer } from "./skillCatalog/SkillImportDrawer";
import { SkillReviewDrawer } from "./skillCatalog/SkillReviewDrawer";
import { SkillsHelpDrawer } from "./skillCatalog/SkillsHelpDrawer";
import { SkillSourcesTab } from "./skillCatalog/SkillSourcesTab";
import { SkillUpdateReview } from "./skillCatalog/SkillUpdateReview";
import { SkillUsageTab } from "./skillCatalog/SkillUsageTab";
import { skillCatalogWords } from "./skillCatalog/skillCatalogText";
import type { CategoryCatalog, SkillList } from "./skillCatalog/skillCatalogTypes";
import { useSkillCatalog } from "./skillCatalog/useSkillCatalog";
import "../../features/settingsKit/adminChannels.css";
import "../../features/policyEngine/policiesPage.css";
import "./policyEngine/policyDrawers.css";
import "./skillCatalog/skillsPage.css";

type PageTab = "catalog" | "categories" | "sources" | "usage";
const TABS: PageTab[] = ["catalog", "categories", "sources", "usage"];
type View =
  | { kind: "tabs" }
  | { kind: "detail"; skillId: string; sub?: DetailTab }
  | { kind: "editor"; skillId: string | null }
  | { kind: "update"; skillId: string };
type Drawer = { kind: "help" } | { kind: "import" } | { kind: "review"; skillId: string } | null;

// Agents & workflows → Skills : the catalog
// status in the header, the tabs Catalog / Categories / Sources & updates / Usage, and the full-page detail, editor
// and update review. Every write goes through the governed lifecycle (draft → four-eyes review → published).
export function AdminSkillsTab(_props: { ctx?: Record<string, unknown> }) {
  const { openAdminTab, visit } = useAdminNavigation();
  const words = skillCatalogWords(useLocale());
  const shownVisit = useRef(visit);
  const [tab, setTab] = useState<PageTab>("catalog");
  const [view, setView] = useState<View>({ kind: "tabs" });
  const [drawer, setDrawer] = useState<Drawer>(null);
  // Bumped by a review decision (publish, approve, reject) so an open detail page reloads its own state.
  const [detailRevision, setDetailRevision] = useState(0);
  const [categoryFilter, setCategoryFilter] = useState("");
  const approvalRule = useApprovalRule();
  const { list, categories, problem, load } = useSkillCatalog();

  // Opening Skills again shows the catalog; an open editor stays, it may hold text that is not saved.
  useEffect(() => {
    if (shownVisit.current === visit) return;
    shownVisit.current = visit;
    setTab("catalog");
    setView((current) => (current.kind === "editor" ? current : { kind: "tabs" }));
    setDrawer((current) => (current?.kind === "review" ? null : current));
  }, [visit]);

  if (problem && !list) return <p className="workspace-classification__message" role="alert" data-testid="skills-error">{problem}</p>;
  if (!list || !categories) return <p className="admin-panel__hint" role="status">{words.loading}</p>;

  const openSkill = (skillId: string, sub?: DetailTab) => { setDrawer(null); setView({ kind: "detail", skillId, sub }); };
  const showTab = (next: PageTab) => { setView({ kind: "tabs" }); setTab(next); };
  const openCategory = (key: string) => { setCategoryFilter(key); showTab("catalog"); };
  const { counts } = list;

  return (
    <div className="skills policies" data-testid="skills-page">
      <SkillsHeader counts={counts} approvalRule={approvalRule} onStatus={() => showTab(counts.updates ? "sources" : "catalog")}
        onHelp={() => setDrawer({ kind: "help" })} />

      {view.kind === "tabs" ? (
        <SkillTabsView tab={tab} showTab={showTab} list={list} categories={categories} categoryFilter={categoryFilter}
          setCategoryFilter={setCategoryFilter} openSkill={openSkill} openCategory={openCategory} setView={setView}
          setDrawer={setDrawer} load={load} />
      ) : (
        <SkillPageView view={view} categories={categories} detailRevision={detailRevision} setView={setView}
          setDrawer={setDrawer} load={load} openCategory={openCategory} openAdminTab={openAdminTab} />
      )}

      <SkillsDrawerSlot drawer={drawer} categories={categories} setDrawer={setDrawer} showTab={showTab} openSkill={openSkill}
        load={load} setDetailRevision={setDetailRevision} openAdminTab={openAdminTab} />
    </div>
  );
}

type SetView = (view: View) => void;
type SetDrawer = (drawer: Drawer) => void;
type OpenAdminTab = ReturnType<typeof useAdminNavigation>["openAdminTab"];

/** The catalog status card (opens Sources when updates wait), the approval rule and Help. */
function SkillsHeader({ counts, approvalRule, onStatus, onHelp }: {
  counts: SkillList["counts"];
  approvalRule: ReturnType<typeof useApprovalRule>;
  onStatus: () => void;
  onHelp: () => void;
}) {
  const locale = useLocale();
  const words = skillCatalogWords(locale);
  return (
    <AdminHeaderActions>
      <button type="button" className="policies__status-card" title={words.statusTitle} data-testid="skills-status-card"
        onClick={onStatus}>
        <span className="policies__status-dot policies__status-dot--enforce" />
        {locale === "de" ? <GermanCounts counts={counts} /> : <EnglishCounts counts={counts} />}
      </button>
      <ApprovalRuleBadge rule={approvalRule} />
      <button type="button" className="admin-panel__action-btn" title={words.helpTitle} data-testid="skills-help"
        onClick={onHelp}>{words.help}</button>
    </AdminHeaderActions>
  );
}

function EnglishCounts({ counts }: { counts: SkillList["counts"] }) {
  return (
    <>
      <span>{counts.published} published</span>
      <span className="policies__status-sep" />
      <span>{counts.drafts} draft{counts.drafts === 1 ? "" : "s"} · {counts.in_review} in review</span>
      {counts.updates ? (
        <>
          <span className="policies__status-sep" />
          <span className="skills__wa">{counts.updates} update{counts.updates === 1 ? "" : "s"} available</span>
        </>
      ) : null}
    </>
  );
}

function GermanCounts({ counts }: { counts: SkillList["counts"] }) {
  return (
    <>
      <span>{counts.published} veröffentlicht</span>
      <span className="policies__status-sep" />
      <span>{counts.drafts} {counts.drafts === 1 ? "Entwurf" : "Entwürfe"} · {counts.in_review} in Prüfung</span>
      {counts.updates ? (
        <>
          <span className="policies__status-sep" />
          <span className="skills__wa">{counts.updates} {counts.updates === 1 ? "Update" : "Updates"} verfügbar</span>
        </>
      ) : null}
    </>
  );
}

/** A skill's full page: its detail, its editor or the review of an upstream update. */
function SkillPageView({ view, categories, detailRevision, setView, setDrawer, load, openCategory, openAdminTab }: {
  view: Exclude<View, { kind: "tabs" }>;
  categories: CategoryCatalog;
  detailRevision: number;
  setView: SetView;
  setDrawer: SetDrawer;
  load: () => Promise<void>;
  openCategory: (key: string) => void;
  openAdminTab: OpenAdminTab;
}) {
  return view.kind === "detail" ? (
    <SkillDetailPage skillId={view.skillId} initialSub={view.sub} categories={categories} revision={detailRevision}
      onBack={() => { setView({ kind: "tabs" }); void load(); }}
      onEdit={(skillId) => setView({ kind: "editor", skillId })}
      onReviewUpdate={(skillId) => setView({ kind: "update", skillId })}
      onOpenReview={(skillId) => setDrawer({ kind: "review", skillId })}
      onOpenCategory={openCategory}
      onOpenWorkspaces={() => openAdminTab("projects")}
      onChanged={load} />
  ) : view.kind === "editor" ? (
    <SkillEditorPage skillId={view.skillId} categories={categories}
      onCancel={() => (view.skillId ? setView({ kind: "detail", skillId: view.skillId }) : setView({ kind: "tabs" }))}
      onSaved={(skillId) => { void load(); setView({ kind: "detail", skillId }); }}
      onOpenReview={(skillId) => { void load(); setView({ kind: "detail", skillId }); setDrawer({ kind: "review", skillId }); }} />
  ) : (
    <SkillUpdateReview skillId={view.skillId}
      onBack={() => setView({ kind: "detail", skillId: view.skillId })}
      onOpenReview={(skillId) => setDrawer({ kind: "review", skillId })}
      onChanged={load} />
  );
}

/** The tabs Catalog / Categories / Sources & updates / Usage and the open tab. */
function SkillTabsView({ tab, showTab, list, categories, categoryFilter, setCategoryFilter, openSkill, openCategory, setView,
  setDrawer, load }: {
  tab: PageTab;
  showTab: (next: PageTab) => void;
  list: SkillList;
  categories: CategoryCatalog;
  categoryFilter: string;
  setCategoryFilter: (key: string) => void;
  openSkill: (skillId: string, sub?: DetailTab) => void;
  openCategory: (key: string) => void;
  setView: SetView;
  setDrawer: SetDrawer;
  load: () => Promise<void>;
}) {
  const words = skillCatalogWords(useLocale());
  return (
    <>
      <SegmentedTabs label={words.viewsLabel} idPrefix="skills" value={tab} testId="skills-tabs"
        onChange={(key) => showTab(key as PageTab)}
        tabs={TABS.map((id) => ({ key: id, label: words.tabs[id], testId: `skills-tab-${id}` }))} />
      {tab === "catalog" ? (
        <SkillCatalogList list={list} categories={categories} categoryFilter={categoryFilter}
          onCategoryFilter={setCategoryFilter}
          onOpen={openSkill}
          onNew={() => setView({ kind: "editor", skillId: null })}
          onImport={() => setDrawer({ kind: "import" })}
          onReviewUpdate={(skillId) => setView({ kind: "update", skillId })} />
      ) : tab === "categories" ? (
        <SkillCategoriesTab categories={categories} onChanged={load} onOpenCategory={openCategory} />
      ) : tab === "sources" ? (
        <SkillSourcesTab rows={list.items} onChanged={load} onOpenSkill={openSkill}
          onReviewUpdate={(skillId) => setView({ kind: "update", skillId })} />
      ) : (
        <SkillUsageTab rows={list.items} onOpenSkill={openSkill} />
      )}
    </>
  );
}

/** The open drawer: help, import or the review of a skill. */
function SkillsDrawerSlot({ drawer, categories, setDrawer, showTab, openSkill, load, setDetailRevision, openAdminTab }: {
  drawer: Drawer;
  categories: CategoryCatalog;
  setDrawer: SetDrawer;
  showTab: (next: PageTab) => void;
  openSkill: (skillId: string, sub?: DetailTab) => void;
  load: () => Promise<void>;
  setDetailRevision: Dispatch<SetStateAction<number>>;
  openAdminTab: OpenAdminTab;
}) {
  return drawer?.kind === "help" ? (
    <SkillsHelpDrawer onClose={() => setDrawer(null)}
      onSources={() => { setDrawer(null); showTab("sources"); }}
      onWorkspaces={() => { setDrawer(null); openAdminTab("projects"); }} />
  ) : drawer?.kind === "import" ? (
    <SkillImportDrawer categories={categories} onClose={() => setDrawer(null)}
      onImported={(skillIds) => { setDrawer(null); void load(); if (skillIds.length === 1) openSkill(skillIds[0]); }} />
  ) : drawer?.kind === "review" ? (
    <SkillReviewDrawer skillId={drawer.skillId} onClose={() => setDrawer(null)}
      onChanged={() => { void load(); setDetailRevision((value) => value + 1); }} />
  ) : null;
}
