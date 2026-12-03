"use client";

import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  CheckCircle2,
  CircleHelp,
  HelpCircle,
  LineChart,
  Newspaper,
  SearchCheck,
} from "lucide-react";
import { useState } from "react";

import { ExplainThis } from "@/components/ai/explain";
import { Badge } from "@/components/ui/badge";
import type { Anomaly, Question } from "@/lib/api/client";

import { NewsPanel } from "./news-panel";
import { showChart } from "./show-chart";

const VERDICTS = {
  data_problem: {
    tone: "caution",
    icon: AlertTriangle,
    label: "Possible data problem",
  },
  likely_real: {
    tone: "ok",
    icon: CheckCircle2,
    label: "Looks like a real change",
  },
  unclear: {
    tone: "neutral",
    icon: CircleHelp,
    label: "Cause not clear from the data",
  },
} as const;

const CHECK_ICONS = {
  data: AlertTriangle,
  check: SearchCheck,
  real: CheckCircle2,
} as const;

const SHOWN_AT_FIRST = 3;

/**
 * Unusual days and months, each with what was checked: a data problem (missing or doubled
 * records, a likely typo) or a real cause (a festival, every region moving together).
 * The verdict is always words plus an icon, never colour alone.
 */
export function AnomalyList({
  sessionId,
  anomalies,
  newsEnabled,
  onWhy,
}: {
  sessionId: string;
  anomalies: Anomaly[];
  newsEnabled: boolean;
  onWhy?: (question: Question) => void;
}) {
  const [all, setAll] = useState(false);
  // News is fetched only for the stretches someone asks about: the free quota is small.
  const [newsFor, setNewsFor] = useState<Set<string>>(new Set());
  const askNews = (id: string) =>
    setNewsFor((current) => new Set(current).add(id));
  const shown = all ? anomalies : anomalies.slice(0, SHOWN_AT_FIRST);
  return (
    <div className="flex flex-col gap-3">
      <div>
        <h2 className="text-xl font-bold">Unusual days and months</h2>
        <p className="text-sm text-ink-muted">
          Compared with what was usual around each one. We checked each for data
          problems and likely causes.
        </p>
      </div>
      <ul className="flex flex-col gap-3">
        {shown.map((anomaly) => {
          const verdict = VERDICTS[anomaly.verdict];
          const Direction =
            anomaly.direction === "up" ? ArrowUpRight : ArrowDownRight;
          return (
            <li
              key={anomaly.id}
              className="flex flex-col gap-3 rounded-lg border border-rule bg-surface p-4"
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="flex gap-3">
                  <span className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-full bg-terrain text-route">
                    <Direction aria-hidden className="size-4" />
                  </span>
                  <div className="flex flex-col gap-1">
                    <p className="font-bold">{anomaly.headline}</p>
                    <p className="text-sm text-ink-muted">{anomaly.detail}</p>
                  </div>
                </div>
                <Badge tone={verdict.tone} className="text-sm">
                  <verdict.icon aria-hidden className="size-3.5" />
                  {verdict.label}
                </Badge>
              </div>
              {anomaly.checks.length > 0 && (
                <ul className="flex flex-col gap-1.5 pl-11 text-sm">
                  {anomaly.checks.map((check) => {
                    const Icon = CHECK_ICONS[check.verdict];
                    return (
                      <li key={check.kind} className="flex gap-2">
                        <Icon
                          aria-hidden
                          className={
                            "mt-0.5 size-4 shrink-0 " +
                            (check.verdict === "real"
                              ? "text-ok"
                              : "text-caution")
                          }
                        />
                        {check.text}
                      </li>
                    );
                  })}
                </ul>
              )}
              <div className="pl-11">
                <ExplainThis
                  sessionId={sessionId}
                  facts={{
                    title: anomaly.headline,
                    lines: [
                      anomaly.detail,
                      ...anomaly.checks.map((c) => c.text),
                    ],
                  }}
                />
              </div>
              {(anomaly.why || anomaly.chart_id || newsEnabled) && (
                <div className="flex flex-wrap gap-x-4 gap-y-1 pl-11">
                  {anomaly.why && onWhy && (
                    <button
                      type="button"
                      onClick={() => onWhy(anomaly.why!)}
                      className="inline-flex items-center gap-1 text-sm font-semibold text-chart-blue underline-offset-4 hover:underline"
                    >
                      <HelpCircle aria-hidden className="size-4" />
                      Why?
                    </button>
                  )}
                  {anomaly.chart_id && (
                    <button
                      type="button"
                      onClick={() => showChart(anomaly.chart_id!)}
                      className="inline-flex items-center gap-1 text-sm font-semibold text-chart-blue underline-offset-4 hover:underline"
                    >
                      <LineChart aria-hidden className="size-4" />
                      See it on the chart
                    </button>
                  )}
                  {newsEnabled &&
                    anomaly.verdict !== "data_problem" &&
                    !newsFor.has(anomaly.id) && (
                      <button
                        type="button"
                        onClick={() => askNews(anomaly.id)}
                        className="inline-flex items-center gap-1 text-sm font-semibold text-chart-blue underline-offset-4 hover:underline"
                      >
                        <Newspaper aria-hidden className="size-4" />
                        News from around then
                      </button>
                    )}
                </div>
              )}
              {newsFor.has(anomaly.id) && (
                <div className="pl-11">
                  <NewsPanel
                    sessionId={sessionId}
                    window={{
                      start: anomaly.start,
                      end: anomaly.end,
                      label: anomaly.label,
                      focus: anomaly.focus,
                      about: `${anomaly.headline} ${anomaly.detail}`,
                    }}
                  />
                </div>
              )}
            </li>
          );
        })}
      </ul>
      {anomalies.length > SHOWN_AT_FIRST && (
        <button
          type="button"
          onClick={() => setAll((v) => !v)}
          className="self-start text-sm font-semibold text-chart-blue underline-offset-4 hover:underline"
        >
          {all ? "Show fewer" : `Show all ${anomalies.length}`}
        </button>
      )}
    </div>
  );
}
