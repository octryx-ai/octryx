import { AREA_LABELS } from "./areaLabels";
import { getWorkspaceDestinations, type WorkspaceDestination } from "./workspaceDestinations";

export function areaDirectory(isAdmin: boolean, canReadWork: boolean, locale: "en" | "de"): WorkspaceDestination[] {
  return getWorkspaceDestinations(isAdmin, canReadWork)
    .map((item) => ({ ...item, label: AREA_LABELS[item.area][locale] }));
}

function normalized(value: string): string {
  return value.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
}

/** The items whose names (either language) or ids contain every word of the query, in their order. It only narrows
 * `items`, so an area withheld from the role is never found; an empty query returns them all. */
export function searchDestinations(items: WorkspaceDestination[], query: string): WorkspaceDestination[] {
  const words = normalized(query).split(/\s+/).filter(Boolean);
  return items.filter((item) => {
    const { en, de } = AREA_LABELS[item.area];
    const searched = normalized([item.label, en, de, item.area, item.adminTab ?? ""].join("\n"));
    return words.every((word) => searched.includes(word));
  });
}
