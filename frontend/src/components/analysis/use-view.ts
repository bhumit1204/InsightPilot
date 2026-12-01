"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo } from "react";

import type { ViewParams } from "@/lib/api/client";

const KEYS = ["measure", "how", "grain", "start", "end", "group"] as const;
const STORAGE_PREFIX = "insightpilot-view:";

/** Keep the last choices for a page, so leaving and coming back keeps them. */
function remember(pathname: string, query: string) {
  try {
    sessionStorage.setItem(STORAGE_PREFIX + pathname, query);
  } catch {
    // storage blocked: the choices still work, they are just not kept between tabs
  }
}

/** The last choices made on a page, as a query string ("" for none). Call from handlers. */
export function rememberedQuery(pathname: string): string {
  try {
    return sessionStorage.getItem(STORAGE_PREFIX + pathname) ?? "";
  } catch {
    return "";
  }
}

/**
 * The user's choices live in the web address (?measure=revenue_inr&grain=quarterly), so a
 * view survives a refresh, can be shared as a link, and the Back button undoes a change.
 */
export function useView() {
  const search = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();

  const view = useMemo<ViewParams>(() => {
    const result: ViewParams = {};
    for (const key of KEYS) {
      const value = search.get(key);
      if (value) result[key] = value;
    }
    const filters = search.getAll("filter");
    if (filters.length) result.filter = filters;
    return result;
  }, [search]);

  const setView = useCallback(
    (next: ViewParams) => {
      const params = new URLSearchParams();
      for (const key of KEYS) {
        const value = next[key];
        if (value) params.set(key, value);
      }
      for (const filter of next.filter ?? []) params.append("filter", filter);
      const query = params.toString();
      remember(pathname, query);
      router.push(query ? `${pathname}?${query}` : pathname, { scroll: false });
    },
    [router, pathname],
  );

  /** Change some choices; a field set to undefined goes back to the app's recommendation. */
  const update = useCallback(
    (changes: ViewParams) => setView({ ...view, ...changes }),
    [view, setView],
  );

  const reset = useCallback(() => setView({}), [setView]);
  const changed = Object.keys(view).length > 0;

  return { view, update, setView, reset, changed };
}
