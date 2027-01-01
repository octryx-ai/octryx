import type { WorkspaceImpact } from "./api";
import { lineage, type Place, type SystemModel } from "./systemMapModel";
import { REST, type Scene, type SceneCard } from "./systemMapScene";
import type { WholeImpact } from "./wholeChangeImpact";

/** What the host knows about a change. `changed` is the shown diff, `impact` only the current inspection. */
export type MapImpact = {
  /** Set instead of `impact` when the marks describe every displayed file of a review. */
  whole?: WholeImpact;
  /** Keys from `visibleChanges`: repository, revision and path, for both sides of the diff. */
  incompleteDiff?: boolean;
  changed?: ReadonlySet<string>;
  impact?: WorkspaceImpact;
  pending?: boolean;
  unavailable?: boolean;
  label?: string;
};

export const MARK_KINDS = ["changed", "affected", "test"] as const;
export type MarkKind = (typeof MARK_KINDS)[number];

/** Files of each kind in one place. A file can count for several kinds. */
export type Marks = Record<MarkKind, number>;

/** The other paths are never matched by name alone: they are counted as another revision or as missing. */
export type Located = { places: Place[]; otherRevision: number; missing: number };

/** `status` is the status of the service; a complete status with known gaps becomes "partial". */
export type Inspection = { state: "none" | "pending" | "unavailable" | "stale" | "failed" | "shown"; status: string };

/** A kind that is absent from `found` is unknown, not zero. */
export type ImpactView = { found: Partial<Record<MarkKind, Located>>; marks: Map<string, Marks>; inspection: Inspection };

type Location = { repository: string; revision: string; path: string };
type Revisions = Map<string, Set<string | null>>;

const ANALYZED = ["ready", "partial", "truncated"];
const noMarks = (): Marks => ({ changed: 0, affected: 0, test: 0 });

// The same key as in reviewScope.ts.
const keyOf = ({ repository, revision, path }: Location) => JSON.stringify([repository, revision, path]);

function readKey(key: string): Location {
  const [repository, revision, path] = JSON.parse(key) as string[];
  return { repository, revision, path };
}

function wholeInspection({ result, coverage }: WholeImpact, workspaceId: string, incompleteDiff?: boolean): Inspection {
  if (!result) return { state: "none", status: "" };
  const { status } = result;
  if (result.workspace_id !== workspaceId) return { state: "stale", status };
  // Without a single analyzed file, an empty result says nothing about the change. Leads from history do not alter that.
  if (!coverage.analyzed) return { state: coverage.skipped ? "unavailable" : "none", status };
  const gaps = incompleteDiff || coverage.otherRepositories || coverage.analyzed < coverage.files || result.limits_reached.length;
  return { state: "shown", status: status === "ready" && gaps ? "partial" : status };
}

function inspectionOf(overlay: MapImpact, workspaceId: string, revisions: Revisions): Inspection {
  const { impact } = overlay;
  const status = impact?.status ?? "";
  if (overlay.pending) return { state: "pending", status };
  if (overlay.unavailable) return { state: "unavailable", status };
  if (overlay.whole) return wholeInspection(overlay.whole, workspaceId, overlay.incompleteDiff);
  if (!impact) return { state: "none", status };
  const known = revisions.get(impact.repository_id);
  if (impact.workspace_id !== workspaceId) return { state: "stale", status };
  if (!ANALYZED.includes(status)) return { state: "failed", status };
  if (known && !known.has(impact.revision)) return { state: "stale", status };
  const gaps = impact.truncated || impact.limits_reached.length || impact.warning_count || impact.warnings.length
    || impact.contract_warnings.length;
  return { state: "shown", status: status === "ready" && gaps ? "partial" : status };
}

/** Both sides of a diff name the same path, so a path only counts as absent when neither side is on the map. */
function locate(locations: Location[], files: Map<string, Place>, revisions: Revisions): Located {
  const paths = new Map<string, Location[]>();
  locations.forEach((item) => {
    const id = JSON.stringify([item.repository, item.path]);
    paths.set(id, [...paths.get(id) ?? [], item]);
  });
  const places = new Set<Place>();
  let otherRevision = 0;
  let missing = 0;
  paths.forEach((sides) => {
    const matches = sides.flatMap((side) => files.get(keyOf(side)) ?? []);
    const known = revisions.get(sides[0].repository);
    if (matches.length) matches.forEach((place) => places.add(place));
    else if (known && !sides.some((side) => known.has(side.revision))) otherRevision += 1;
    else missing += 1;
  });
  return { places: [...places].sort((left, right) => left.search.localeCompare(right.search)), otherRevision, missing };
}

export function buildImpactView(model: SystemModel, workspaceId: string, overlay?: MapImpact): ImpactView | null {
  if (!overlay || (!overlay.changed && !overlay.impact && !overlay.whole &&!overlay.pending && !overlay.unavailable)) return null;
  const files = new Map<string, Place>();
  model.places.forEach((place) => { if (place.file) files.set(keyOf(place.file), place); });
  const revisions: Revisions = new Map();
  model.root.children.forEach(({ repository, revision }) => {
    revisions.set(repository, (revisions.get(repository) ?? new Set<string | null>()).add(revision));
  });

  const inspection = inspectionOf(overlay, workspaceId, revisions);
  const found: ImpactView["found"] = {};
  if (overlay.changed) found.changed = locate([...overlay.changed].map(readKey), files, revisions);
  const source = overlay.whole ? overlay.whole.result : overlay.impact;
  if (source && inspection.state === "shown") {
    found.affected = locate(source.affected_files, files, revisions);
    found.test = locate(source.test_candidates, files, revisions);
  }

  const marks = new Map<string, Marks>();
  MARK_KINDS.forEach((kind) => found[kind]?.places.forEach((file) => lineage(file).forEach((place) => {
    const counts = marks.get(place.id) ?? noMarks();
    counts[kind] += 1;
    marks.set(place.id, counts);
  })));
  return { found, marks, inspection };
}

/** The card for the other pages carries what the visible cards leave over. */
export function cardMarks(view: ImpactView | null, scene: Scene, card: SceneCard): Marks | undefined {
  if (!view) return undefined;
  if (card.folded) {
    const total = noMarks();
    for (const place of card.folded) {
      const counts = view.marks.get(place.id);
      if (counts) for (const kind of MARK_KINDS) total[kind] += counts[kind];
    }
    return total;
  }
  if (card.id !== REST) return view.marks.get(card.id);
  const rest = { ...noMarks(), ...view.marks.get(scene.scope.id) };
  scene.cards.forEach((item) => {
    const shown = item.inside ? view.marks.get(item.id) : undefined;
    if (shown) MARK_KINDS.forEach((kind) => { rest[kind] -= shown[kind]; });
  });
  return rest;
}
