"use client";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { ChartSpec } from "@/lib/api/client";
import { useAnalysis } from "@/lib/api/hooks";

import { AnomalyList } from "./anomaly-list";
import { AskSection, useAsking } from "./ask-section";
import { Chart } from "./chart";
import { FirstTimeTips } from "./first-time-tips";
import { InsightList } from "./insight-list";
import { useView } from "./use-view";
import { ViewControls } from "./view-controls";

/**
 * Line charts take the full width; bar charts sit side by side in pairs, so the grid
 * has no gaps. The server's order is kept within each kind.
 */
function arrange(charts: ChartSpec[]): ChartSpec[] {
  const [first, ...rest] = charts;
  const bars = rest.filter((c) => c.kind === "bar");
  const lines = rest.filter((c) => c.kind === "line");
  return first ? [first, ...bars, ...lines] : [];
}

/** What the data says (insights first), then the charts that show it. */
export function AnalysisSection({
  sessionId,
  totalRows,
}: {
  sessionId: string;
  totalRows: number;
}) {
  const { view, update, setView, reset, changed } = useView();
  const asking = useAsking(sessionId);
  const analysis = useAnalysis(sessionId, view);

  if (analysis.error) {
    return (
      <section aria-label="Charts and insights" className="flex flex-col items-start gap-3">
        <p role="alert" className="text-ink-muted">
          The charts could not be made: {analysis.error.message}
        </p>
        <div className="flex gap-2">
          <Button variant="secondary" size="sm" onClick={() => void analysis.refetch()}>
            Try again
          </Button>
          {changed && (
            <Button variant="ghost" size="sm" onClick={reset}>
              Start over
            </Button>
          )}
        </div>
      </section>
    );
  }

  if (!analysis.data) {
    return (
      <section aria-label="Charts and insights" aria-busy className="flex flex-col gap-4">
        <p className="text-sm text-ink-muted">Finding what stands out…</p>
        <div className="grid gap-3 md:grid-cols-2">
          <Skeleton className="h-20 md:col-span-2" />
          <Skeleton className="h-20" />
          <Skeleton className="h-20" />
        </div>
        <Skeleton className="h-72" />
      </section>
    );
  }

  const { charts, insights } = analysis.data;
  const busy = analysis.isPlaceholderData;
  const controls = (
    <ViewControls
      analysis={analysis.data}
      view={view}
      onChange={(changes, replaceAll) => (replaceAll ? setView(changes) : update(changes))}
      onReset={reset}
      changed={changed}
      totalRows={totalRows}
      busy={busy}
    />
  );
  if (!charts.length && !insights.length) {
    if (analysis.data.rows === 0) {
      return <section aria-label="Charts and insights">{controls}</section>;
    }
    return (
      <section
        aria-label="Charts and insights"
        className="chart-paper rounded-lg border-2 border-dashed border-rule bg-surface p-8 text-center"
      >
        <p className="mx-auto max-w-md text-ink-muted">
          There is not enough here to chart. Charts need a column of dates, or a column that sorts
          rows into groups (like region or product), alongside the numbers.
        </p>
      </section>
    );
  }

  const fade = "transition-opacity" + (busy ? " pointer-events-none opacity-50" : "");
  return (
    <section aria-label="Charts and insights" className="flex flex-col gap-8">
      <FirstTimeTips />
      {insights.length > 0 && (
        <div className={`flex flex-col gap-3 ${fade}`}>
          <h2 className="text-xl font-bold">What stands out</h2>
          <InsightList insights={insights} onWhy={asking.run} />
        </div>
      )}
      {analysis.data.anomalies.length > 0 && (
        <div className={fade}>
          <AnomalyList
            sessionId={sessionId}
            anomalies={analysis.data.anomalies}
            newsEnabled={analysis.data.news_enabled}
            onWhy={asking.run}
          />
        </div>
      )}
      <AskSection sessionId={sessionId} controls={analysis.data.controls} asking={asking} />
      <div className="flex flex-col gap-3">
        <h2 className="text-xl font-bold">Explore the charts</h2>
        {controls}
      </div>
      {charts.length > 0 && (
        <div className={`grid items-start gap-4 lg:grid-cols-2 ${fade}`}>
          {arrange(charts).map((spec) => (
            <div key={spec.id} className={spec.kind === "line" ? "lg:col-span-2" : undefined}>
              <Chart spec={spec} />
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
