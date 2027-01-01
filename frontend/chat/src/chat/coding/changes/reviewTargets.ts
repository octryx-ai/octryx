// What a reviewer can open: changed files per repository and run, planned files without a shown change, and files that
// only recorded or unsaved feedback names. Pure: no React.
import type { WorkCodingReviewEvent } from "../../work/workCodingReviewTypes";
import type { WorkChangeUnit } from "../../work/workPullRequestTypes";
import { recordValue } from "../codingSessionValues";
import type { ChangeCheckout, ChangeFile, ChangeView } from "./types";

/** Where a changed file was read; saved with feedback, because the same path can exist in several repositories. */
export type ChangeOrigin = {
  repositoryId: string;
  repository: string;
  runId: string;
  /** The whole view's revision; it also moves when another repository is selected. */
  revision: string;
  /** The checkout's own revision; null from a server that sends none. */
  checkoutRevision: string | null;
  base: string | null;
  head: string | null;
};

export type ReviewTarget = {
  key: string;
  /** Empty when the server withheld the path: such a file can be opened, but not commented on. */
  path: string;
  origin: ChangeOrigin | null;
  file: ChangeFile | null;
  planned: boolean;
};

export type CheckoutGroup = { key: string; checkout: ChangeCheckout; targets: ReviewTarget[] };
export type ReviewGroups = {
  checkouts: CheckoutGroup[];
  planned: ReviewTarget[];
  feedback: ReviewTarget[];
  /** Whether "planned, but not changed" is proven: every offered repository was read completely. */
  provesUnchanged: boolean;
};

export const changedPath = (file: ChangeFile) => file.new_path ?? file.old_path ?? "";

export const pathTarget = (path: string, planned: boolean): ReviewTarget =>
  ({ key: path, path, origin: null, file: null, planned });

// A run names "<provider>:<owner>/<repository>"; a Change Unit names the record, with or without its owner.
export function sameRepository(name: string, reference: string): boolean {
  const wanted = name.trim().toLowerCase();
  const full = reference.trim().toLowerCase();
  const path = full.slice(full.indexOf(":") + 1);
  return Boolean(wanted) && (wanted === full || wanted === path || (!wanted.includes("/") && path.endsWith(`/${wanted}`)));
}

// A planned path is a file, or a folder written as "folder/" or "folder/**".
export function planCovers(planned: string, path: string): boolean {
  const folder = planned.endsWith("/**") ? planned.slice(0, -2) : planned.endsWith("/") ? planned : null;
  return folder ? path.startsWith(folder) : planned === path;
}

const pathsOf = (file: ChangeFile) => [file.old_path, file.new_path].filter((path): path is string => path !== null);

function plannedIn(repository: string, file: ChangeFile, candidates: string[], units: WorkChangeUnit[]): string[] {
  return candidates.filter((planned) => {
    if (!pathsOf(file).some((path) => planCovers(planned, path))) return false;
    const owners = units.filter((unit) => unit.expected_paths.some((path) => path.trim() === planned));
    // A path that Change Units name is planned only in their repositories.
    return owners.length === 0 || owners.some((unit) => sameRepository(unit.repository_name, repository));
  });
}

const checkoutKey = (checkout: ChangeCheckout) => JSON.stringify([checkout.repository_id, checkout.run_id]);

export function eventBelongsTo(event: WorkCodingReviewEvent, target: Pick<ReviewTarget, "path" | "origin">): boolean {
  if (!target.path || event.file_path !== target.path) return false;
  const repositoryId = recordValue(event.metadata)?.repository_id;
  // Feedback without a repository was given to the path alone and shows on every file with it.
  return !target.origin || typeof repositoryId !== "string" || repositoryId === target.origin.repositoryId;
}

/** How feedback relates to the change on screen; only "current" feedback speaks about exactly this code. */
export type EventBasis = "current" | "earlier_revision" | "other_run" | "not_recorded";

export function eventBasis(event: WorkCodingReviewEvent, origin: ChangeOrigin | null): EventBasis {
  // Without a shown change there is no revision to compare with.
  if (!origin) return "current";
  const metadata = recordValue(event.metadata);
  if (typeof metadata?.change_run_id !== "string" || typeof metadata.change_revision !== "string") return "not_recorded";
  if (metadata.change_run_id !== origin.runId) return "other_run";
  const checkout = metadata.change_checkout_revision;
  const same = typeof checkout === "string" && origin.checkoutRevision
    ? checkout === origin.checkoutRevision : metadata.change_revision === origin.revision;
  return same ? "current" : "earlier_revision";
}

type GroupInput = {
  view: ChangeView | null;
  /** All repositories the run offers are part of the view. */
  allRepositories: boolean;
  candidates: string[];
  units: WorkChangeUnit[];
  events: WorkCodingReviewEvent[];
  /** Files with unsaved feedback; they stay listed when their repository or run is no longer shown. */
  drafts: ReviewTarget[];
};

export function reviewGroups({ view, allRepositories, candidates, units, events, drafts }: GroupInput): ReviewGroups {
  const met = new Set<string>();
  const checkouts = (view?.checkouts ?? []).map((checkout) => {
    const origin: ChangeOrigin = { repositoryId: checkout.repository_id, repository: checkout.repository, runId: checkout.run_id,
      revision: view?.revision ?? "", checkoutRevision: checkout.revision ?? null, base: checkout.base, head: checkout.head };
    // The checkout's own revision keeps a draft on its file while other repositories are selected or left out.
    const identity = origin.checkoutRevision ?? origin.revision;
    const targets = checkout.files.map((file, index): ReviewTarget => {
      const plans = plannedIn(checkout.repository, file, candidates, units);
      plans.forEach((path) => met.add(path));
      const path = changedPath(file);
      return { key: JSON.stringify([checkout.repository_id, checkout.run_id, identity, path || index]), path, origin, file, planned: plans.length > 0 };
    });
    return { key: checkoutKey(checkout), checkout, targets };
  });
  const planned = candidates.filter((path) => !met.has(path)).map((path) => pathTarget(path, true));

  const listed = [...checkouts.flatMap((group) => group.targets), ...planned];
  // A draft outside the current selection retains its provenance, never an old diff.
  const feedback: ReviewTarget[] = drafts.filter((draft) => !listed.some((target) => target.key === draft.key))
    .map((draft) => ({ ...draft, file: null }));
  for (const event of events) {
    if (event.file_path && ![...listed, ...feedback].some((target) => eventBelongsTo(event, target))) {
      feedback.push(pathTarget(event.file_path, false));
    }
  }
  const provesUnchanged = Boolean(view?.complete) && allRepositories && checkouts.length > 0 && checkouts.every(({ checkout }) =>
    checkout.state === "available" && !checkout.files_truncated && checkout.uncertainties.length === 0
    && checkout.files.every((file) => pathsOf(file).length > 0));
  return { checkouts, planned, feedback, provesUnchanged };
}

export const allTargets = (groups: ReviewGroups): ReviewTarget[] =>
  [...groups.checkouts.flatMap((group) => group.targets), ...groups.planned, ...groups.feedback];

// The chosen path in the loaded change: in the same run, then in the same repository, never in another repository.
function samePlace(targets: ReviewTarget[], chosen: ReviewTarget | null): ReviewTarget | undefined {
  if (!chosen?.path) return undefined;
  const origin = chosen.origin;
  const samePath = targets.filter((target) => target.path === chosen.path);
  if (!origin) return samePath[0];
  const sameRepo = samePath.filter((target) => target.origin?.repositoryId === origin.repositoryId);
  // A target without an origin names the path alone, for example while the change loads.
  return sameRepo.find((target) => target.origin?.runId === origin.runId) ?? sameRepo[0]
    ?? samePath.find((target) => !target.origin);
}

/** The file to show: the chosen one, else its place in the loaded change, else the first with feedback, else the first. */
export function openTarget(targets: ReviewTarget[], chosen: ReviewTarget | null, events: WorkCodingReviewEvent[]): ReviewTarget | null {
  return targets.find((target) => target.key === chosen?.key)
    ?? samePlace(targets, chosen)
    ?? targets.find((target) => events.some((event) => eventBelongsTo(event, target)))
    ?? targets[0]
    ?? null;
}

/** The Change Unit that plans this file, in the file's own repository when that is known. */
export function unitForTarget(units: WorkChangeUnit[], target: ReviewTarget | null): WorkChangeUnit | undefined {
  if (!target?.path) return undefined;
  const origin = target.origin;
  return units.find((unit) => unit.expected_paths.some((path) => planCovers(path.trim(), target.path))
    && (!origin || sameRepository(unit.repository_name, origin.repository)));
}
