"use client";

import { Lightbulb, MousePointerClick, Sparkles, X } from "lucide-react";
import { useState, useSyncExternalStore } from "react";

const STORAGE_KEY = "insightpilot-tips-seen";

const TIPS = [
  {
    icon: Sparkles,
    title: "Start here",
    text: "“What stands out” lists the most important things in your data, in plain words. Tap “Why?” to see what caused a change.",
  },
  {
    icon: Lightbulb,
    title: "Explore and Ask",
    text: "The Explore tab has all the charts and the choices behind them. The Ask tab answers questions in one line.",
  },
  {
    icon: MousePointerClick,
    title: "Tap a chart",
    text: "Tap a point or bar for why it changed, news from then, and comparisons. “Show numbers” turns any chart into a table.",
  },
];

/** Three tips for people new to dashboards. Shown until dismissed, then never again. */
function seenBefore(): boolean {
  try {
    return localStorage.getItem(STORAGE_KEY) === "1";
  } catch {
    return false; // storage blocked (private window): show the tips for this visit
  }
}

const noSubscription = () => () => {};

export function FirstTimeTips() {
  // Read from the browser after hydration; the server never shows the tips.
  const seen = useSyncExternalStore(noSubscription, seenBefore, () => true);
  const [dismissed, setDismissed] = useState(false);

  if (seen || dismissed) return null;

  const dismiss = () => {
    setDismissed(true);
    try {
      localStorage.setItem(STORAGE_KEY, "1");
    } catch {
      // nothing to remember it in; they will see the tips once more next time
    }
  };

  return (
    <aside
      aria-label="How to use this page"
      className="relative rounded-lg border border-chart-blue/40 bg-terrain p-4 pr-12 sm:p-5 sm:pr-12"
    >
      <h2 className="font-bold">New here? Three things to know</h2>
      <ol className="mt-3 grid gap-4 sm:grid-cols-3">
        {TIPS.map(({ icon: Icon, title, text }, index) => (
          <li key={title} className="flex gap-3">
            <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-surface text-chart-blue">
              <Icon aria-hidden className="size-4" />
              <span className="sr-only">{index + 1}.</span>
            </span>
            <div>
              <p className="font-semibold">{title}</p>
              <p className="text-sm text-ink-muted">{text}</p>
            </div>
          </li>
        ))}
      </ol>
      <button
        type="button"
        onClick={dismiss}
        aria-label="Got it, hide these tips"
        className="absolute top-3 right-3 rounded-md p-1.5 text-ink-muted hover:bg-surface hover:text-ink"
      >
        <X aria-hidden className="size-4" />
      </button>
      <button
        type="button"
        onClick={dismiss}
        className="mt-4 text-sm font-semibold text-chart-blue underline-offset-4 hover:underline"
      >
        Got it
      </button>
    </aside>
  );
}
