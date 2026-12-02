"use client";

import { ImagePlus, X } from "lucide-react";
import { useId, useRef, useState } from "react";

import type { ReportCover } from "@/lib/api/client";
import { cn } from "@/lib/cn";

const MAX_LOGO_BYTES = 500 * 1024;

/** A line of the cover you type straight into, like a box on a form. */
function CoverField({
  label,
  value,
  placeholder,
  onChange,
  className,
  maxLength,
}: {
  label: string;
  value: string;
  placeholder: string;
  onChange: (value: string) => void;
  className?: string;
  maxLength: number;
}) {
  const id = useId();
  return (
    <div className="flex flex-col">
      <label htmlFor={id} className="sr-only">
        {label}
      </label>
      <textarea
        id={id}
        rows={1}
        value={value}
        placeholder={placeholder}
        maxLength={maxLength}
        // One line of text that wraps, like a heading in the editor.
        onKeyDown={(event) => {
          if (event.key === "Enter") event.preventDefault();
        }}
        onChange={(event) => onChange(event.target.value.replace(/\n/g, " "))}
        className={cn(
          "field-sizing-content resize-none overflow-hidden w-full rounded-md border border-transparent bg-transparent px-2 py-1 -mx-2 outline-none placeholder:text-ink-muted/60 hover:border-rule focus:border-chart-blue",
          className,
        )}
      />
    </div>
  );
}

/** The first page of the PDF: logo, organisation, title, who made it and when. */
export function CoverEditor({
  cover,
  onChange,
}: {
  cover: ReportCover;
  onChange: (cover: ReportCover) => void;
}) {
  const file = useRef<HTMLInputElement>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const set = (patch: Partial<ReportCover>) => onChange({ ...cover, ...patch });

  const pickLogo = (picked: File | undefined) => {
    setProblem(null);
    if (!picked) return;
    if (!["image/png", "image/jpeg"].includes(picked.type)) {
      setProblem("Use a PNG or JPEG picture for the logo.");
      return;
    }
    if (picked.size > MAX_LOGO_BYTES) {
      setProblem("That picture is too large. Use one under 500 KB.");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => set({ logo: String(reader.result) });
    reader.readAsDataURL(picked);
  };

  return (
    <section aria-label="Cover page" className="flex flex-col gap-1">
      <div className="mb-6 flex min-h-16 items-center gap-3">
        {cover.logo ? (
          <div className="group relative">
            {/* A data URL the user picked: next/image adds nothing here. */}
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={cover.logo}
              alt="Your logo"
              className="max-h-16 max-w-48 object-contain"
            />
            <button
              type="button"
              aria-label="Remove logo"
              title="Remove logo"
              onClick={() => set({ logo: null })}
              className="absolute -top-2 -right-2 grid size-6 place-items-center rounded-full border border-rule bg-paper text-ink-muted shadow-sm hover:text-danger"
            >
              <X aria-hidden className="size-3.5" />
            </button>
          </div>
        ) : (
          <button
            type="button"
            onClick={() => file.current?.click()}
            className="inline-flex h-16 items-center gap-2 rounded-lg border-2 border-dashed border-rule px-4 text-sm font-semibold text-ink-muted hover:border-chart-blue hover:text-ink"
          >
            <ImagePlus aria-hidden className="size-5" />
            Add your logo
          </button>
        )}
        <input
          ref={file}
          type="file"
          accept="image/png,image/jpeg"
          className="hidden"
          onChange={(event) => {
            pickLogo(event.target.files?.[0]);
            event.target.value = "";
          }}
        />
        {problem && (
          <p role="alert" className="text-sm text-danger">
            {problem}
          </p>
        )}
      </div>
      <CoverField
        label="Organisation"
        value={cover.organisation ?? ""}
        placeholder="Your organisation"
        maxLength={120}
        onChange={(organisation) => set({ organisation })}
        className="text-sm font-semibold tracking-wide text-ink-muted uppercase"
      />
      <CoverField
        label="Report title"
        value={cover.title ?? ""}
        placeholder="Report title"
        maxLength={160}
        onChange={(title) => set({ title })}
        className="text-3xl font-bold tracking-tight sm:text-4xl"
      />
      <CoverField
        label="Subtitle"
        value={cover.subtitle ?? ""}
        placeholder="A line about what this report covers"
        maxLength={240}
        onChange={(subtitle) => set({ subtitle })}
        className="text-lg text-ink-muted"
      />
      <div className="mt-6 grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
        <div>
          <span className="text-xs font-semibold text-ink-muted">
            Prepared by
          </span>
          <CoverField
            label="Prepared by"
            value={cover.prepared_by ?? ""}
            placeholder="Your name"
            maxLength={120}
            onChange={(prepared_by) => set({ prepared_by })}
          />
        </div>
        <div>
          <span className="text-xs font-semibold text-ink-muted">Date</span>
          <CoverField
            label="Date"
            value={cover.date ?? ""}
            placeholder="Date"
            maxLength={40}
            onChange={(date) => set({ date })}
          />
        </div>
      </div>
    </section>
  );
}
