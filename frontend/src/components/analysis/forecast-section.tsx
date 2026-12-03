"use client";

import { Check, FilePlus2, Newspaper, Telescope } from "lucide-react";
import Link from "next/link";

import { chartBlock, paragraph, text } from "@/components/report/blocks";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useAddToReport, useForecast } from "@/lib/api/hooks";

import { useAsking } from "./asking";
import { Chart } from "./chart";

const TRUST = {
  good: { tone: "ok", label: "Tested: close" },
  rough: { tone: "caution", label: "Rough hint" },
} as const;

const iso = (d: Date) => d.toISOString().slice(0, 10);

/** What's next: the coming months as a range, tested on the past, plus the latest news. */
export function ForecastSection({
  sessionId,
  newsEnabled,
  topic,
}: {
  sessionId: string;
  newsEnabled: boolean;
  topic: string;
}) {
  const forecast = useForecast(sessionId);
  const report = useAddToReport(sessionId);
  const { showNews } = useAsking();
  const data = forecast.data;

  const latestNews = () => {
    const today = new Date();
    const weekAgo = new Date(today.getTime() - 7 * 86_400_000);
    showNews({ start: iso(weekAgo), end: iso(today), label: "the last week" });
  };

  return (
    <section aria-labelledby="whats-next" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2
          id="whats-next"
          className="flex items-center gap-2 text-xl font-bold"
        >
          <Telescope aria-hidden className="size-5 text-chart-blue" />
          What&apos;s next
        </h2>
        {newsEnabled && (
          <Button variant="ghost" size="sm" onClick={latestNews}>
            <Newspaper aria-hidden />
            Latest news on {topic}
          </Button>
        )}
      </div>
      {forecast.isError ? (
        <p className="text-sm text-ink-muted">
          The forecast could not be worked out.
        </p>
      ) : !data ? (
        <Skeleton className="h-64" />
      ) : data.reliability === "none" ? (
        <p className="rounded-lg border border-dashed border-rule p-4 text-sm text-ink-muted">
          {data.headline} {data.detail}
        </p>
      ) : (
        <div className="flex flex-col gap-3">
          <div className="flex flex-col gap-1">
            <p className="flex flex-wrap items-center gap-2 text-lg font-semibold text-balance">
              {data.headline}
              <Badge tone={TRUST[data.reliability].tone}>
                {TRUST[data.reliability].label}
              </Badge>
            </p>
            {data.points.length > 0 && (
              <ul className="flex flex-col gap-0.5 text-sm text-ink-muted">
                {data.points.map((point) => (
                  <li key={point}>{point}</li>
                ))}
              </ul>
            )}
          </div>
          {data.chart && <Chart spec={data.chart} />}
          <p className="text-xs text-ink-muted">
            {data.detail} Worked out with plain maths from your data; no AI.
          </p>
          {data.chart && (
            <div className="flex flex-wrap items-center gap-3">
              <Button
                variant="secondary"
                size="sm"
                disabled={report.isPending || report.isSuccess}
                onClick={() =>
                  report.mutate([
                    paragraph(
                      text(data.headline, ["bold"]),
                      text(` ${data.detail ?? ""}`),
                    ),
                    chartBlock(data.chart!),
                  ])
                }
              >
                <FilePlus2 aria-hidden />
                Add to report
              </Button>
              {report.isSuccess && (
                <span
                  role="status"
                  className="flex items-center gap-1.5 text-sm text-ink-muted"
                >
                  <Check aria-hidden className="size-4 text-ok" />
                  Added.
                  <Link
                    href={`/sessions/${sessionId}/report`}
                    className="font-semibold text-ink underline underline-offset-4"
                  >
                    Open the report
                  </Link>
                </span>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
