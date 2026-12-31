// The impact starts of the code map: the reviewed file, a file of the system map and a node of a result.
import type { indexedSide } from "../changes/reviewImpactModel";
import { nodeLabel } from "./codeMapModel";
import type { SystemFile } from "./systemMapModel";
import type { ImpactStart } from "./useCodeMap";

/** The reviewed file on its indexed commit. */
export type ReviewPoint = NonNullable<ReturnType<typeof indexedSide>>;

export const pointStart = (point: ReviewPoint, selected: string[]): ImpactStart => ({
  label: point.path,
  selection: { repository_ids: selected, repository_id: point.repositoryId, revision: point.revision, path: point.path },
});

export const fileStart = (file: SystemFile, selected: string[]): ImpactStart => ({
  label: file.path,
  selection: { repository_ids: selected, repository_id: file.repository, revision: file.revision, path: file.path },
});

type StartNode = { name: string | null; path: string; repository: string; revision: string };

export const nodeStart = (node: StartNode, nodeId: string, selected: string[]): ImpactStart => ({
  label: nodeLabel(node),
  selection: { repository_ids: selected, repository_id: node.repository, revision: node.revision, node_id: nodeId },
});

export const isReviewedFile = (point: ReviewPoint | null, repository: string, revision: string, path?: string) =>
  Boolean(point && path === point.path && repository === point.repositoryId && revision === point.revision);
