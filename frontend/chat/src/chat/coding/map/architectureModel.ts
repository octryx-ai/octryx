import type { ImpactPath, WorkspaceImpact } from "./api";
import { pathLevel, stepLevel, type EvidenceLevel } from "./codeMapModel";

export type ArchitectureFile = {
  id: string;
  module: string;
  path: string;
  name: string;
  nodeIds: string[];
  /** 0 is the start of the change; null is a linked test that no impact path reaches. */
  distance: number | null;
  level: EvidenceLevel | null;
  test: boolean;
  /** The impact path to explain when this file is chosen; for a linked test, the code it tests. */
  target: string | null;
};

export type ArchitectureModule = {
  id: string; group: string; directory: string; files: ArchitectureFile[]; distance: number | null;
};

export type ArchitectureGroup = { id: string; repository: string; revision: string };

/** One recorded edge between two files. `from` and `to` follow the impact, `source` is the side the relation reads from. */
export type ArchitectureLink = {
  id: string; from: string; to: string; source: string; relation: string; level: EvidenceLevel;
};

export type ArchitectureModel = {
  groups: ArchitectureGroup[];
  modules: ArchitectureModule[];
  files: Map<string, ArchitectureFile>;
  /** File of every node, linked tests included. */
  fileOf: Map<string, string>;
  links: ArchitectureLink[];
  paths: Map<string, ImpactPath>;
  /** Distances that have a module, in order; null (linked tests) comes last. */
  columns: (number | null)[];
};

type Place = { repository: string; revision: string; path: string };

const key = (...parts: string[]) => JSON.stringify(parts);
const last = Number.MAX_SAFE_INTEGER;
const order = (distance: number | null) => distance ?? last;

function bestPath(paths: ImpactPath[]): ImpactPath | undefined {
  const rank = (path: ImpactPath) => (path.evidence === "structure" ? last / 2 : 0) + path.distance;
  return [...paths].sort((left, right) => rank(left) - rank(right))[0];
}

/** The files, modules and repositories of the nodes added so far. */
function createPlaces() {
  const groups = new Map<string, ArchitectureGroup>();
  const modules = new Map<string, ArchitectureModule>();
  const files = new Map<string, ArchitectureFile>();
  const fileOf = new Map<string, string>();

  function addNode(nodeId: string, { repository, revision, path }: Place): ArchitectureFile {
    const known = files.get(fileOf.get(nodeId) ?? "");
    if (known) return known;
    const id = key(repository, revision, path);
    let file = files.get(id);
    if (!file) {
      const cut = path.lastIndexOf("/");
      const directory = path.slice(0, Math.max(cut, 0));
      const group = key(repository, revision);
      const module = key(repository, revision, directory);
      file = { id, module, path, name: path.slice(cut + 1), nodeIds: [], distance: null, level: null, test: false, target: null };
      files.set(id, file);
      if (!groups.has(group)) groups.set(group, { id: group, repository, revision });
      const owner: ArchitectureModule = modules.get(module) ?? { id: module, group, directory, files: [], distance: null };
      owner.files.push(file);
      modules.set(module, owner);
    }
    file.nodeIds.push(nodeId);
    fileOf.set(nodeId, id);
    return file;
  }

  return { groups, modules, files, fileOf, addNode };
}

type Places = ReturnType<typeof createPlaces>;

function placeFiles(impact: WorkspaceImpact, paths: Map<string, ImpactPath>, { files, addNode }: Places) {
  const seeds = new Set(impact.seed_ids);
  impact.nodes.forEach((node) => addNode(node.id, node));
  files.forEach((file) => {
    const own = file.nodeIds.flatMap((id) => paths.get(id) ?? []);
    const best = bestPath(own);
    const origin = file.nodeIds.some((id) => seeds.has(id));
    file.distance = origin ? 0 : best?.distance ?? null;
    file.level = origin || !best ? null : pathLevel(best);
    file.target = best && !(origin && best.evidence === "structure") ? best.node_id : null;
    file.test = own.some((path) => path.test_candidate);
  });
  impact.test_candidates.forEach((item) => {
    const file = addNode(item.node_id, item);
    file.test = true;
    if (!file.target && item.source_node_id && paths.has(item.source_node_id)) file.target = item.source_node_id;
  });
}

function collectLinks(impact: WorkspaceImpact, fileOf: Map<string, string>): ArchitectureLink[] {
  const links = new Map<string, ArchitectureLink>();
  function addLink(id: string, from: string, to: string, source: string, relation: string, confidence?: string | null) {
    const start = fileOf.get(from);
    const end = fileOf.get(to);
    if (!start || !end || links.has(id)) return;
    links.set(id, { id, from: start, to: end, source: source === from ? start : end, relation, level: stepLevel(relation, confidence) });
  }
  impact.paths.forEach((path) => path.edge_ids.forEach((id, index) => {
    const dependent = path.node_ids[index + 1];
    addLink(id, path.node_ids[index], dependent, dependent, path.relations[index], path.confidence[index]);
  }));
  impact.edges.forEach(({ id, source_node_id: source, target_node_id: target, relation, confidence }) => {
    // The source depends on the target, except for tests: there the change reaches the test.
    if (relation === "tested_by") addLink(id, source, target, source, relation, confidence);
    else addLink(id, target, source, source, relation, confidence);
  });
  impact.test_candidates.forEach(({ edge_id: id, source_node_id: source, node_id: test, confidence }) => {
    if (id && source) addLink(id, source, test, source, "tested_by", confidence);
  });
  return [...links.values()];
}

export function buildArchitecture(impact: WorkspaceImpact): ArchitectureModel {
  const paths = new Map(impact.paths.map((path) => [path.node_id, path]));
  const places = createPlaces();
  const { groups, modules, files, fileOf } = places;
  placeFiles(impact, paths, places);
  const links = collectLinks(impact, fileOf);

  modules.forEach((module) => {
    module.files.sort((left, right) => order(left.distance) - order(right.distance) || left.path.localeCompare(right.path));
    module.distance = module.files[0].distance;
  });
  const isStart = (group: ArchitectureGroup) => group.repository === impact.repository_id
    && (!impact.revision || group.revision === impact.revision);
  return {
    files, fileOf, paths, modules: [...modules.values()], links,
    groups: [...groups.values()].sort((left, right) => Number(isStart(right)) - Number(isStart(left))),
    columns: [...new Set([...modules.values()].map((module) => module.distance))].sort((left, right) => order(left) - order(right)),
  };
}
