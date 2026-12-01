import type { ValueFormat } from "@/lib/api/client";
import { formatBig, formatMoney } from "@/lib/humanize";

/** One value as people say it: ₹4.4 crore, $124,034, 2.7 billion, 17.43. */
export function formatChartValue(value: number | null | undefined, format: ValueFormat): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "No data";
  if (format.percent) return percent(value);
  if (format.currency) {
    // Outside India, an average salary or price reads better exact ($124,034) than "$124K".
    // In India, "₹14.1 lakh" is how people say it, so it stays in lakh like everything else.
    if (format.average && !format.indian && Math.abs(value) < 1e7) {
      const symbol = { INR: "₹", USD: "$", GBP: "£", EUR: "€", SGD: "S$" }[format.currency];
      const digits = new Intl.NumberFormat(format.indian ? "en-IN" : "en", {
        maximumFractionDigits: 0,
      }).format(value);
      return symbol ? `${symbol}${digits}` : `${format.currency} ${digits}`;
    }
    return formatMoney(value, format.currency);
  }
  return formatBig(value, format.indian);
}

/** Axis ticks: shorter, since there are many of them. */
export function formatAxisValue(value: number, format: ValueFormat): string {
  if (format.percent) return percent(value);
  if (format.currency) return formatMoney(value, format.currency);
  const abs = Math.abs(value);
  if (format.indian) {
    if (abs >= 1e7) return `${round(value / 1e7)} Cr`;
    if (abs >= 1e5) return `${round(value / 1e5)} L`;
  }
  if (abs >= 1e3) {
    return new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(
      value,
    );
  }
  return String(round(value));
}

/** 0.123 -> "12%", 0.045 -> "4.5%". */
function percent(fraction: number): string {
  const pct = fraction * 100;
  return `${Math.abs(pct) >= 10 ? Math.round(pct) : Math.round(pct * 10) / 10}%`;
}

function round(value: number): number {
  return Math.abs(value) >= 100 ? Math.round(value) : Math.round(value * 10) / 10;
}
