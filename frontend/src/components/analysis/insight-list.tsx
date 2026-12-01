"use client";

import { ArrowDownRight, ArrowUpRight, Lightbulb } from "lucide-react";

import type { InsightCard } from "@/lib/api/client";

import { showChart } from "./view-controls";

const ICONS = { up: ArrowUpRight, down: ArrowDownRight, neutral: Lightbulb };
const SPOKEN = { up: "Rise", down: "Fall", neutral: "Finding" };

/**
 * The key findings, most important first. Up and down are shown with arrows, not
 * red and green: whether a rise is good depends on what is rising (sales or costs).
 */
export function InsightList({ insights }: { insights: InsightCard[] }) {
  return (
    <ol className="grid gap-3 md:grid-cols-2">
      {insights.map((card, index) => {
        const Icon = ICONS[card.direction];
        return (
          <li
            key={card.id}
            className={
              "flex gap-3 rounded-lg border border-rule bg-surface p-4" +
              (index === 0 ? " md:col-span-2" : "")
            }
          >
            <span className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-full bg-terrain text-chart-blue">
              <Icon aria-hidden className="size-4" />
              <span className="sr-only">{SPOKEN[card.direction]}:</span>
            </span>
            <div className="flex flex-col gap-1">
              <p className={index === 0 ? "text-lg font-bold" : "font-bold"}>{card.headline}</p>
              {card.detail && <p className="text-sm text-ink-muted">{card.detail}</p>}
              {card.chart_id && (
                <a
                  href={`#chart-${card.chart_id}`}
                  onClick={(event) => {
                    event.preventDefault();
                    showChart(card.chart_id!);
                  }}
                  className="self-start text-sm text-chart-blue underline-offset-4 hover:underline"
                >
                  See the chart
                </a>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
