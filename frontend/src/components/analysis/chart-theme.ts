"use client";

import { useEffect, useState } from "react";

/** Colours read from the CSS tokens, so charts follow the light or dark theme. */
export type ChartColors = {
  series: string[];
  other: string;
  ink: string;
  muted: string;
  rule: string;
  surface: string;
  route: string; // marks what is worth a closer look (unusual points)
};

function read(): ChartColors {
  const style = getComputedStyle(document.documentElement);
  const token = (name: string) => style.getPropertyValue(name).trim();
  return {
    series: [1, 2, 3, 4].map((n) => token(`--series-${n}`)),
    other: token("--series-other"),
    ink: token("--ink"),
    muted: token("--ink-muted"),
    rule: token("--rule"),
    surface: token("--surface"),
    route: token("--route"),
  };
}

/**
 * The current chart colours. Re-read when the theme toggle changes `data-theme`
 * or, with no saved choice, when the system switches between light and dark.
 */
export function useChartColors(): ChartColors | null {
  const [colors, setColors] = useState<ChartColors | null>(null);

  useEffect(() => {
    const update = () => setColors(read());
    update();
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    media.addEventListener("change", update);
    window.addEventListener("insightpilot-theme-change", update);
    return () => {
      media.removeEventListener("change", update);
      window.removeEventListener("insightpilot-theme-change", update);
    };
  }, []);

  return colors;
}
