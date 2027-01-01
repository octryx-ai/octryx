// Reads every Work item of a list, a few pages at a time.
import type { WorkItem } from "./workItemTypes";

export type WorkItemsPage = { items: WorkItem[]; total: number | null; nextOffset: number | null };

export type CompleteLoadOptions = {
  /** False once nobody waits for the list any more: no further page is asked for and the load rejects. */
  isCurrent?: () => boolean;
  /** The list kept changing and items are missing; without this callback the load rejects instead. */
  onIncomplete?: (loaded: number, total: number) => void;
};

type ReadPage = (offset: number, limit: number) => Promise<WorkItemsPage>;

export const WORK_ITEM_PAGES_AT_ONCE = 4;
const MAX_PASSES = 2;

export async function loadEveryWorkItem(loadPage: ReadPage, pageSize: number,
  { isCurrent = () => true, onIncomplete }: CompleteLoadOptions = {}): Promise<WorkItem[]> {
  const read: ReadPage = async (offset, limit) => {
    if (!isCurrent()) throw new Error("The work item list is no longer needed");
    return loadPage(offset, limit);
  };
  let seen = new Map<string, WorkItem>();
  let total = 0;
  // Offsets shift when the list changes between two pages, so an unsettled pass is read once more.
  for (let pass = 0; pass < MAX_PASSES; pass += 1) {
    const pages = await readPages(read, pageSize);
    const found = new Map(pages.flatMap((page) => page.items).map((item) => [item.id, item]));
    const last = pages[pages.length - 1].total;
    if (last === null) return [...found.values()];
    total = last;
    const steady = pages.every((page) => page.total === last);
    if (steady && found.size >= last) return [...found.values()];
    seen = found;
  }
  if (seen.size < total) {
    if (!onIncomplete) throw new Error(`Only ${seen.size} of ${total} work items could be loaded`);
    onIncomplete(seen.size, total);
  }
  return [...seen.values()];
}

async function readPages(read: ReadPage, pageSize: number): Promise<WorkItemsPage[]> {
  const first = await read(0, pageSize);
  if (first.nextOffset === null || !first.items.length) return [first];
  if (first.total === null) return readOneByOne(read, pageSize, first);
  // The server may cap the limit; its own page size keeps offsets aligned.
  const step = Math.min(pageSize, first.nextOffset);
  const offsets: number[] = [];
  for (let offset = first.nextOffset; offset < first.total; offset += step) offsets.push(offset);
  return [first, ...await readTogether(offsets, (offset) => read(offset, step))];
}

async function readOneByOne(read: ReadPage, pageSize: number, first: WorkItemsPage): Promise<WorkItemsPage[]> {
  const pages = [first];
  let page = first;
  while (page.nextOffset !== null && page.items.length) {
    page = await read(page.nextOffset, pageSize);
    pages.push(page);
  }
  // One total decides for the whole list, and this server's first page had none.
  return pages.map((entry) => ({ ...entry, total: null }));
}

async function readTogether(offsets: number[], read: (offset: number) => Promise<WorkItemsPage>): Promise<WorkItemsPage[]> {
  const pages: WorkItemsPage[] = [];
  let next = 0;
  let failed = false;
  const worker = async () => {
    while (!failed && next < offsets.length) {
      const index = next;
      next += 1;
      try {
        pages[index] = await read(offsets[index]);
      } catch (error) {
        failed = true;
        throw error;
      }
    }
  };
  await Promise.all(Array.from({ length: Math.min(WORK_ITEM_PAGES_AT_ONCE, offsets.length) }, worker));
  return pages;
}
