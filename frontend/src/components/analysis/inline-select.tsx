"use client";

import { ChevronDown } from "lucide-react";

export type Option = { value: string; label: string; disabled?: boolean; title?: string };

/** A dropdown that sits inside a sentence. A native select: works with keyboards and phones. */
export function InlineSelect({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: Option[];
  onChange: (value: string) => void;
}) {
  return (
    <span className="relative inline-flex items-center">
      <select
        aria-label={label}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="max-w-[16rem] cursor-pointer appearance-none truncate rounded-md border border-rule bg-surface py-1 pr-7 pl-2 font-semibold text-chart-blue hover:bg-terrain focus-visible:outline-2 focus-visible:outline-focus"
      >
        {options.map((o) => (
          <option key={o.value} value={o.value} disabled={o.disabled} title={o.title}>
            {o.label}
          </option>
        ))}
      </select>
      <ChevronDown
        aria-hidden
        className="pointer-events-none absolute right-2 size-4 text-chart-blue"
      />
    </span>
  );
}
