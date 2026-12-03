"use client";

import { ExternalLink, LoaderCircle, Newspaper, Sparkles } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useHealth, useNews, useRelatedNews } from "@/lib/api/hooks";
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
  about?: string | null; // the change in a sentence, so AI can say which headlines may relate
};

export function NewsPanel({
  sessionId,
  window,
}: {
  sessionId: string;
  window: NewsWindow;
}) {
  const news = useNews(sessionId, window.start, window.end, window.focus, true);
  const ai = useHealth().data?.ai ?? false;
  const related = useRelatedNews(sessionId);
  const reasons = new Map(
    (related.data?.related ?? []).map((r) => [r.index, r.reason]),
  );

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
        <span role="alert">
          The news could not be searched: {news.error.message}
        </span>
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
          {ai && window.about && !related.data && (
            <div className="flex flex-col gap-1">
              <button
                type="button"
                disabled={related.isPending}
                onClick={() =>
                  related.mutate({
                    about: window.about!,
                    headlines: result.items.map((i) => ({
                      title: i.title,
                      snippet: i.snippet,
                    })),
                  })
                }
                className="inline-flex items-center gap-1.5 self-start text-sm font-semibold text-chart-blue underline-offset-4 hover:underline disabled:opacity-60"
              >
                <Sparkles aria-hidden className="size-4" />
                {related.isPending
                  ? "Reading the headlines…"
                  : "Which of these might be related?"}
              </button>
              <p className="text-xs text-ink-muted">
                Sends these public headlines and one line about the change, with
                names hidden.
              </p>
              {related.error && (
                <p role="alert" className="text-xs text-ink-muted">
                  {related.error.message}
                </p>
              )}
            </div>
          )}
          {related.data && (
            <p className="text-xs text-ink-muted">
              {related.data.related.length
                ? "AI marked the headlines that may be related. That is a possibility, not proof."
                : "AI found no headline that looks related."}
            </p>
          )}
          <ul className="flex flex-col gap-2">
            {result.items.map((item, index) => (
              <li
                key={item.url}
                className={
                  "text-sm" +
                  (reasons.has(index)
                    ? " rounded-md border-l-4 border-chart-blue bg-terrain p-2"
                    : "")
                }
              >
                <a
                  href={item.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-start gap-1 font-semibold text-chart-blue underline-offset-4 hover:underline"
                >
                  {item.title}
                  <ExternalLink
                    aria-hidden
                    className="mt-0.5 size-3.5 shrink-0"
                  />
                  <span className="sr-only">(opens in a new tab)</span>
                </a>
                <p className="text-xs text-ink-muted">
                  {item.source}
                  {item.published && <> · {formatDate(item.published)}</>}
                </p>
                {item.snippet && (
                  <p className="text-ink-muted">{item.snippet}</p>
                )}
                {reasons.has(index) && (
                  <p className="mt-1 flex items-start gap-1.5 text-xs">
                    <Sparkles
                      aria-hidden
                      className="mt-0.5 size-3 shrink-0 text-chart-blue"
                    />
                    {reasons.get(index)}
                  </p>
                )}
              </li>
            ))}
          </ul>
          <p className="text-xs text-ink-muted">
            Searched for: {result.searched_for}. News from the same days may not
            be the cause. Only these words and the dates were sent, never your
            data.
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
