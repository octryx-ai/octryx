// The system map as places: workspace > repository at a revision > folders > files. Independent of any change.
import { labelOf, repositoryLabels, type RepositoryLabels } from "./repositoryNames";

export type SystemRepository = { id: string; name: string; revision: string | null; state: string };
export type SystemFile = { id: string; repository: string; revision: string; path: string };
/** The source file depends on the target file. */
export type SystemLink = { source: string; target: string; count: number; verified: boolean; relations: string[] };

export type SystemGraph = {
  workspace_id: string;
  status: "ready" | "partial";
  limits_reached: string[];
  repositories: SystemRepository[];
  files: SystemFile[];
  links: SystemLink[];
};

export type Place = {
  id: string;
  kind: "root" | "repository" | "folder" | "file";
  label: string;
  /** The full name of a repository, whose label can be shortened. Empty for every other place. */
  name: string;
  path: string;
  repository: string;
  revision: string | null;
  state: string;
  parent: Place | null;
  children: Place[];
  file: SystemFile | null;
  files: number;
  /** Dependencies that leave or enter this place, over the whole graph. */
  outgoing: number;
  incoming: number;
  /** The part of them that connects to another repository. */
  crossing: number;
  search: string;
};

export type SystemModel = { root: Place; places: Map<string, Place>; links: SystemLink[] };

export const fileKey = (id: string) => `file:${id}`;

/** The place itself, then everything around it up to the workspace. */
export function lineage(place: Place): Place[] {
  const chain: Place[] = [];
  for (let current: Place | null = place; current; current = current.parent) chain.push(current);
  return chain;
}

const newPlace = (id: string, kind: Place["kind"], label: string, parent: Place | null, extra: Partial<Place> = {}): Place => ({
  id, kind, label, parent, name: "", path: "", repository: parent?.repository ?? "", revision: parent?.revision ?? null, state: "",
  children: [], file: null, files: 0, outgoing: 0, incoming: 0, crossing: 0, search: "", ...extra,
});

/** Folds folders that only lead to one other folder, and counts files. */
function settle(place: Place, places: Map<string, Place>, repositoryName: string) {
  while (place.kind !== "root" && place.children.length === 1 && place.children[0].kind === "folder") {
    const [only] = place.children;
    places.delete(only.id);
    if (place.kind === "folder") place.label += `/${only.label}`;
    place.path = only.path;
    place.children = only.children;
    place.children.forEach((child) => { child.parent = place; });
  }
  const name = place.kind === "repository" ? place.name : repositoryName;
  place.search = `${name}/${place.path}`.toLowerCase();
  place.children.forEach((child) => settle(child, places, name));
  place.files = place.file ? 1 : place.children.reduce((sum, child) => sum + child.files, 0);
}

/** A link known only from a pinned revision is a lead. It is drawn, but it is not a dependency found in the code. */
const isRevisionLead = ({ relations }: SystemLink) => relations.length > 0 && relations.every((relation) => relation === "revision_pin");

function countLink(link: SystemLink, places: Map<string, Place>) {
  if (isRevisionLead(link)) return;
  const from = places.get(fileKey(link.source));
  const to = places.get(fileKey(link.target));
  if (!from || !to) return;
  const around = new Set(lineage(from));
  const common = lineage(to).find((place) => around.has(place));
  const add = (start: Place, side: "outgoing" | "incoming") => {
    for (const place of lineage(start)) {
      if (place === common) return;
      place[side] += link.count;
      if (from.repository !== to.repository) place.crossing += link.count;
    }
  };
  add(from, "outgoing");
  add(to, "incoming");
}

/** `labels` can cover more repositories than the graph, so a repository keeps its label when the selection changes. */
export function buildSystem(graph: SystemGraph, labels: RepositoryLabels = repositoryLabels(graph.repositories)): SystemModel {
  const root = newPlace("root", "root", "", null);
  const places = new Map([[root.id, root]]);
  const known = new Map(graph.repositories.map((item) => [item.id, item]));

  const ensure = (id: string, parent: Place, create: () => Place) => {
    const found = places.get(id);
    if (found) return found;
    const place = create();
    places.set(id, place);
    parent.children.push(place);
    return place;
  };
  const repositoryPlace = (repository: string, revision: string | null) => {
    const id = JSON.stringify(["repository", repository, revision]);
    const { short, full } = labelOf(labels, repository);
    return ensure(id, root, () => newPlace(id, "repository", short, root,
      { name: full, repository, revision, state: known.get(repository)?.state ?? "" }));
  };

  graph.files.forEach((file) => {
    const parts = file.path.split("/").filter(Boolean);
    const name = parts.pop() ?? file.path;
    let parent = repositoryPlace(file.repository, file.revision);
    parts.forEach((label, index) => {
      const path = parts.slice(0, index + 1).join("/");
      const id = JSON.stringify(["folder", file.repository, file.revision, path]);
      const around = parent;
      parent = ensure(id, around, () => newPlace(id, "folder", label, around, { path }));
    });
    const id = fileKey(file.id);
    const folder = parent;
    ensure(id, folder, () => newPlace(id, "file", name, folder, { path: file.path, file }));
  });
  // A repository without files stays visible, so a missing index is not mistaken for a missing repository.
  const filled = new Set(root.children.map((place) => place.repository));
  known.forEach((item) => { if (!filled.has(item.id)) repositoryPlace(item.id, item.revision); });

  settle(root, places, "");
  const links = graph.links.filter((link) => link.source !== link.target
    && places.has(fileKey(link.source)) && places.has(fileKey(link.target)));
  links.forEach((link) => countLink(link, places));
  places.forEach((place) => place.children.sort((left, right) => right.crossing - left.crossing
    || right.incoming + right.outgoing - left.incoming - left.outgoing || left.label.localeCompare(right.label)));
  return { root, places, links };
}

/** A workspace with a single repository opens inside it. */
export function homeOf({ root }: SystemModel): Place {
  const [only, ...others] = root.children;
  return only?.children.length && !others.length ? only : root;
}

export function linksOfFile(model: SystemModel, fileId: string): SystemLink[] {
  return model.links.filter((link) => link.source === fileId || link.target === fileId);
}

/** Every word must occur in the repository name or path; matches in the name of the place come first. */
export function searchPlaces(model: SystemModel, query: string): Place[] {
  const terms = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (!terms.length) return [];
  const rank = (place: Place) => {
    const label = place.label.toLowerCase();
    const name = place.name.toLowerCase() || label;
    if ([label, name].includes(terms.join(" "))) return 0;
    if (label.startsWith(terms[0]) || name.startsWith(terms[0])) return 1;
    return terms.every((term) => name.includes(term)) ? 2 : 3;
  };
  return [...model.places.values()]
    .filter((place) => place.kind !== "root" && terms.every((term) => place.search.includes(term)))
    .map((place) => ({ place, rank: rank(place) }))
    .sort((left, right) => left.rank - right.rank || left.place.path.length - right.place.path.length
      || left.place.search.localeCompare(right.place.search))
    .map(({ place }) => place);
}
