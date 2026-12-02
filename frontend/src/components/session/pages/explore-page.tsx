"use client";

import { SlidersHorizontal } from "lucide-react";
import { useEffect, useState } from "react";

import { AnomalyList } from "@/components/analysis/anomaly-list";
import { useAsking } from "@/components/analysis/asking";
import { InteractiveChart } from "@/components/analysis/chart-actions";
import { ExplorePanel } from "@/components/analysis/explore-panel";
import { showChart } from "@/components/analysis/show-chart";
import { useView } from "@/components/analysis/use-view";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { ChartSpec } from "@/lib/api/client";
import { useAnalysis, useProfile } from "@/lib/api/hooks";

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

/** The charts, with what they show in a panel beside them, and the unusual days below. */
export function ExplorePage({ sessionId }: { sessionId: string }) {
  const { view, update, reset, changed } = useView();
  const analysis = useAnalysis(sessionId, view);
  const profile = useProfile(sessionId);
  const { ask } = useAsking();
  const ready = Boolean(analysis.data);
  const [panelOpen, setPanelOpen] = useState(false);

  // Arriving from a link to one chart or to the unusual days: go there once it is drawn.
  useEffect(() => {
    if (!ready) return;
    const hash = window.location.hash.slice(1);
    if (hash.startsWith("chart-")) showChart(hash.slice("chart-".length));
    else if (hash) document.getElementById(hash)?.scrollIntoView({ behavior: "smooth" });
  }, [ready]);

  if (analysis.error) {
    return (
      <div className="flex flex-col items-start gap-3">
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
      </div>
    );
  }
  if (!analysis.data) {
    return (
      <div aria-busy className="grid gap-6 lg:grid-cols-[300px_minmax(0,1fr)]">
        <Skeleton className="h-96" />
        <div className="flex flex-col gap-4">
          <Skeleton className="h-72" />
          <Skeleton className="h-56" />
        </div>
      </div>
    );
  }

  const data = analysis.data;
  const busy = analysis.isPlaceholderData;
  const panel = (
    <ExplorePanel
      analysis={data}
      view={view}
      onChange={update}
      onReset={reset}
      changed={changed}
      totalRows={profile.data?.rows ?? data.rows}
      busy={busy}
    />
  );
  const fade = "transition-opacity" + (busy ? " pointer-events-none opacity-50" : "");

  return (
    <div className="grid items-start gap-6 lg:grid-cols-[300px_minmax(0,1fr)]">
      <aside className="flex flex-col gap-3 lg:sticky lg:top-4">
        {/* On phones the choices fold away above the charts; one panel either way. */}
        <button
          type="button"
          aria-expanded={panelOpen}
          aria-controls="explore-panel"
          onClick={() => setPanelOpen((v) => !v)}
          className="flex items-center justify-center gap-2 rounded-lg border border-rule bg-surface p-3 font-semibold lg:hidden"
        >
          <SlidersHorizontal aria-hidden className="size-4" />
          {panelOpen ? "Hide the choices" : "Change what the charts show"}
        </button>
        <div id="explore-panel" className={panelOpen ? "block" : "hidden lg:block"}>
          {panel}
        </div>
      </aside>

      <div className="flex min-w-0 flex-col gap-8">
        {data.charts.length > 0 ? (
          <div className={`grid items-start gap-4 xl:grid-cols-2 ${fade}`}>
            {arrange(data.charts).map((spec) => (
              <div key={spec.id} className={spec.kind === "line" ? "xl:col-span-2" : undefined}>
                <InteractiveChart spec={spec} analysis={data} sessionId={sessionId} />
              </div>
            ))}
          </div>
        ) : (
          <p className="chart-paper rounded-lg border-2 border-dashed border-rule bg-surface p-8 text-center text-ink-muted">
            {data.rows === 0
              ? "No rows match these choices. Widen the dates or remove a filter."
              : "There is not enough here to chart. Charts need a column of dates, or a column " +
                "that sorts rows into groups (like region or product), alongside the numbers."}
          </p>
        )}

        {data.anomalies.length > 0 && (
          <div id="unusual" className={`scroll-mt-24 ${fade}`}>
            <AnomalyList
              sessionId={sessionId}
              anomalies={data.anomalies}
              newsEnabled={data.news_enabled}
              onWhy={ask}
            />
          </div>
        )}
      </div>
    </div>
  );
}
