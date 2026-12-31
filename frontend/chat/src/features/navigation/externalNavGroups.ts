import type { AdminExternalNavEntry } from "./AdminExternalNav";

export function externalOnlyGroups(entries: AdminExternalNavEntry[], ownGroups: string[]): Array<{ label: string; entries: AdminExternalNavEntry[] }> {
  const groups: Array<{ label: string; entries: AdminExternalNavEntry[] }> = [];
  for (const entry of entries) {
    if (ownGroups.includes(entry.group)) continue;
    const group = groups.find((item) => item.label === entry.group);
    if (group) group.entries.push(entry);
    else groups.push({ label: entry.group, entries: [entry] });
  }
  return groups;
}
