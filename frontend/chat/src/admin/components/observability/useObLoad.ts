import { useCallback, useEffect, useRef, useState } from "react";

import type { ReadJsonFn } from "../../hooks/useAdminTabLoader.types";
import { readErrorMessage } from "./obFormat";

export type ObLoad<T> = {
  data: T | null;
  // Whether `data` answers the address asked for now; false while the previous filters' rows are still shown.
  current: boolean;
  error: string | null;
  loading: boolean;
  reload: () => Promise<void>;
};

/** Loads `url`. Only the newest request counts, and a failed query never keeps rows of different filters. */
export function useObLoad<T>(readJson: ReadJsonFn, url: string, fallback: string, delayMs = 0): ObLoad<T> {
  const [loaded, setLoaded] = useState<{ url: string; data: T } | null>(null);
  const [failed, setFailed] = useState<{ url: string; message: string } | null>(null);
  const [loading, setLoading] = useState(true);
  const request = useRef(0);

  const reload = useCallback(async () => {
    request.current += 1;
    const mine = request.current;
    setLoading(true);
    try {
      const data = await readJson<T>(url);
      if (mine !== request.current) return;
      setLoaded({ url, data });
      setFailed(null);
    } catch (error) {
      if (mine !== request.current) return;
      setFailed({ url, message: readErrorMessage(error, "") });
    }
    setLoading(false);
  }, [readJson, url]);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    if (delayMs) {
      setLoading(true);
      timer = setTimeout(() => void reload(), delayMs);
    } else void reload();
    return () => {
      request.current += 1;
      clearTimeout(timer);
    };
    // The delay belongs to the address it came with; a change of it alone must not load again.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reload]);

  const current = loaded?.url === url;
  const error = failed?.url === url ? failed.message || fallback : null;
  return { data: loaded && (current || !error) ? loaded.data : null, current, error, loading, reload };
}

/** The number of pages; a page beyond the filtered result moves to the last one. */
export function usePageInRange(list: ObLoad<{ total: number; page_size: number }>, page: number, onPage: (page: number) => void): number {
  const { data, current } = list;
  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : page;
  useEffect(() => {
    if (data && current && page > pages) onPage(pages);
  }, [data, current, page, pages, onPage]);
  return pages;
}
