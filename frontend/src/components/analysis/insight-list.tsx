"use client";

import { ArrowDownRight, ArrowUpRight, HelpCircle, Lightbulb } from "lucide-react";

import type { InsightCard, Question } from "@/lib/api/client";

import { showChart } from "./show-chart";

const ICONS = { up: ArrowUpRight, down: ArrowDownRight, neutral: Lightbulb };
const SPOKEN = { up: "Rise", down: "Fall", neutral: "Finding" };

/**
 * The key findings, most important first. Up and down are shown with arrows, not
 * red and green: whether a rise is good depends on what is rising (sales or costs).
 */
export function InsightList({
  insights,
  onWhy,
}: {
  insights: InsightCard[];
  onWhy?: (question: Question) => void;
}) {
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
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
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
                {card.why && onWhy && (
                  <button
                    type="button"
                    onClick={() => onWhy(card.why!)}
                    className="inline-flex items-center gap-1 text-sm font-semibold text-chart-blue underline-offset-4 hover:underline"
                  >
                    <HelpCircle aria-hidden className="size-4" />
                    Why?
                  </button>
                )}
              </div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
