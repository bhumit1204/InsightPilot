"use client";

import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  CircleHelp,
} from "lucide-react";
import Link from "next/link";

import { useAsking } from "@/components/analysis/asking";
import { InteractiveChart } from "@/components/analysis/chart-actions";
import { ForecastSection } from "@/components/analysis/forecast-section";
import { FirstTimeTips } from "@/components/analysis/first-time-tips";
import { InsightList } from "@/components/analysis/insight-list";
import { keyFigure, storySentence } from "@/components/session/data-story";
import { Readiness } from "@/components/session/readiness";
import { FocusBar, StartChoice } from "@/components/session/start-choice";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { Anomaly } from "@/lib/api/client";
import {
  useAnalysis,
  useDataContext,
  useFocus,
  useProfile,
} from "@/lib/api/hooks";

const VERDICTS = {
  data_problem: {
    tone: "caution",
    icon: AlertTriangle,
    label: "Possible data problem",
  },
  likely_real: { tone: "ok", icon: CheckCircle2, label: "Looks real" },
  unclear: { tone: "neutral", icon: CircleHelp, label: "Cause not clear" },
} as const;

const SHOWN_UNUSUAL = 3;

/** The biggest departures from usual first: those are worth a look before the rest. */
function biggestFirst(anomalies: Anomaly[]): Anomaly[] {
  const size = (a: Anomaly) =>
    a.expected ? Math.abs(a.value / a.expected - 1) : 0;
  return [...anomalies].sort((a, b) => size(b) - size(a));
}

/** "Start here": what the data is, what stands out, the main chart, and what is worth a look. */
export function OverviewPage({ sessionId }: { sessionId: string }) {
  const profile = useProfile(sessionId);
  const context = useDataContext(sessionId);
  const analysis = useAnalysis(sessionId);
  const focus = useFocus(sessionId);
  const { ask } = useAsking();
  const explore = `/sessions/${sessionId}/explore`;

  const ctx = context.data?.context;
  const figure = profile.data ? keyFigure(profile.data, ctx) : null;

  return (
    <div className="flex flex-col gap-10">
      {profile.data && (
        <p className="max-w-3xl text-lg text-ink-muted">
          {storySentence(profile.data, ctx)}
          {figure && <> {figure}</>}
        </p>
      )}

      <Readiness sessionId={sessionId} />
      {focus.data?.focus.mode === "unset" ? (
        <StartChoice sessionId={sessionId} />
      ) : (
        <>
          {focus.data && (
            <FocusBar
              sessionId={sessionId}
              focus={focus.data.focus}
              sentence={focus.data.sentence}
            />
          )}
          <FirstTimeTips />

          {analysis.error ? (
            <div className="flex flex-col items-start gap-3">
              <p role="alert" className="text-ink-muted">
                The findings could not be worked out: {analysis.error.message}
              </p>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => void analysis.refetch()}
              >
                Try again
              </Button>
            </div>
          ) : !analysis.data ? (
            <div aria-busy className="flex flex-col gap-4">
              <p className="text-sm text-ink-muted">Finding what stands out…</p>
              <div className="grid gap-3 md:grid-cols-2">
                <Skeleton className="h-20 md:col-span-2" />
                <Skeleton className="h-20" />
                <Skeleton className="h-20" />
              </div>
              <Skeleton className="h-72" />
            </div>
          ) : (
            <>
              {analysis.data.insights.length > 0 && (
                <section
                  aria-labelledby="findings"
                  className="flex flex-col gap-3"
                >
                  <h2 id="findings" className="text-xl font-bold">
                    What stands out
                  </h2>
                  <InsightList
                    insights={analysis.data.insights}
                    onWhy={ask}
                    chartHref={(id) =>
                      id === "trend" ? null : `${explore}#chart-${id}`
                    }
                  />
                </section>
              )}

              {analysis.data.charts[0] && (
                <section
                  aria-labelledby="main-chart"
                  className="flex flex-col gap-3"
                >
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <h2 id="main-chart" className="text-xl font-bold">
                      The main chart
                    </h2>
                    <Link
                      href={explore}
                      className="inline-flex items-center gap-1 text-sm font-semibold text-chart-blue underline-offset-4 hover:underline"
                    >
                      More charts in Explore
                      <ArrowRight aria-hidden className="size-4" />
                    </Link>
                  </div>
                  <InteractiveChart
                    spec={analysis.data.charts[0]}
                    analysis={analysis.data}
                    sessionId={sessionId}
                  />
                </section>
              )}

              <ForecastSection
                sessionId={sessionId}
                newsEnabled={analysis.data.news_enabled}
                topic={ctx?.domain_label.toLowerCase() ?? "your field"}
              />

              {analysis.data.anomalies.length > 0 && (
                <section
                  aria-labelledby="worth-a-look"
                  className="flex flex-col gap-3"
                >
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <h2 id="worth-a-look" className="text-xl font-bold">
                      Worth a look
                    </h2>
                    <Link
                      href={`${explore}#unusual`}
                      className="inline-flex items-center gap-1 text-sm font-semibold text-chart-blue underline-offset-4 hover:underline"
                    >
                      Causes, checks and news in Explore
                      <ArrowRight aria-hidden className="size-4" />
                    </Link>
                  </div>
                  <ul className="flex flex-col divide-y divide-rule rounded-lg border border-rule bg-surface">
                    {biggestFirst(analysis.data.anomalies)
                      .slice(0, SHOWN_UNUSUAL)
                      .map((anomaly) => {
                        const verdict = VERDICTS[anomaly.verdict];
                        return (
                          <li
                            key={anomaly.id}
                            className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-3"
                          >
                            <div className="flex flex-col">
                              <span className="font-semibold">
                                {anomaly.headline}
                              </span>
                              <span className="text-sm text-ink-muted">
                                {anomaly.detail}
                              </span>
                            </div>
                            <Badge tone={verdict.tone}>
                              <verdict.icon aria-hidden className="size-3.5" />
                              {verdict.label}
                            </Badge>
                          </li>
                        );
                      })}
                  </ul>
                  {analysis.data.anomalies.length > SHOWN_UNUSUAL && (
                    <p className="text-sm text-ink-muted">
                      And {analysis.data.anomalies.length - SHOWN_UNUSUAL} more
                      in Explore.
                    </p>
                  )}
                </section>
              )}

              {!analysis.data.charts.length &&
                !analysis.data.insights.length && (
                  <p className="chart-paper rounded-lg border-2 border-dashed border-rule bg-surface p-8 text-center text-ink-muted">
                    There is not enough here to chart. Charts need a column of
                    dates, or a column that sorts rows into groups (like region
                    or product), alongside the numbers.
                  </p>
                )}
            </>
          )}
        </>
      )}
    </div>
  );
}
