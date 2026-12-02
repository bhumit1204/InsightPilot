"use client";

import { ExternalLink, LoaderCircle, Newspaper } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useNews } from "@/lib/api/hooks";
import { formatDate } from "@/lib/format";

/**
 * Headlines from the days around an unusual stretch. Clearly a hint, not a cause:
 * news from the same week is not proof that it moved the numbers.
 */
export type NewsWindow = {
  start: string; // ISO dates of the stretch; the search adds a few days either side
  end: string;
  label: string; // "May 2020", "25 Mar – 31 Mar 2020"
  focus?: string | null; // a group that caused it, to narrow the search
};

export function NewsPanel({ sessionId, window }: { sessionId: string; window: NewsWindow }) {
  const news = useNews(sessionId, window.start, window.end, window.focus, true);

  if (news.isPending) {
    return (
      <p className="flex items-center gap-2 text-sm font-semibold text-chart-blue">
        <LoaderCircle aria-hidden className="size-4 animate-spin" />
        Searching the news from around then…
      </p>
    );
  }
  if (news.isError) {
    return (
      <div className="flex flex-wrap items-center gap-2 text-sm text-ink-muted">
        <span role="alert">The news could not be searched: {news.error.message}</span>
        <Button variant="ghost" size="sm" onClick={() => void news.refetch()}>
          Try again
        </Button>
      </div>
    );
  }

  const result = news.data;
  return (
    <section
      aria-label={`News from around ${window.label}`}
      className="flex flex-col gap-2 rounded-md border border-rule bg-paper p-3"
    >
      <p className="flex items-center gap-2 text-sm font-semibold">
        <Newspaper aria-hidden className="size-4 text-chart-blue" />
        News from {formatDate(result.start)} to {formatDate(result.end)}
      </p>
      {result.items.length > 0 ? (
        <>
          <ul className="flex flex-col gap-2">
            {result.items.map((item) => (
              <li key={item.url} className="text-sm">
                <a
                  href={item.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-start gap-1 font-semibold text-chart-blue underline-offset-4 hover:underline"
                >
                  {item.title}
                  <ExternalLink aria-hidden className="mt-0.5 size-3.5 shrink-0" />
                  <span className="sr-only">(opens in a new tab)</span>
                </a>
                <p className="text-xs text-ink-muted">
                  {item.source}
                  {item.published && <> · {formatDate(item.published)}</>}
                </p>
                {item.snippet && <p className="text-ink-muted">{item.snippet}</p>}
              </li>
            ))}
          </ul>
          <p className="text-xs text-ink-muted">
            Searched for: {result.searched_for}. News from the same days may not be the cause. Only
            these words and the dates were sent, never your data.
          </p>
        </>
      ) : (
        <p className="text-sm text-ink-muted">
          {result.message ?? "No news found for those dates."}
        </p>
      )}
    </section>
  );
}
