"use client";

import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { AnalysisSection } from "@/components/analysis/analysis-section";
import { ReportLink } from "@/components/analysis/report-link";
import { ColumnTable } from "@/components/session/column-table";
import { ContextEditor } from "@/components/session/context-editor";
import { keyFigure, storySentence, storyTitle } from "@/components/session/data-story";
import { DeleteSessionButton } from "@/components/session/delete-session-button";
import { ReadingProgress } from "@/components/session/reading-progress";
import { TidyNotes } from "@/components/session/tidy-notes";
import { Button, buttonVariants } from "@/components/ui/button";
import { useDataContext, useProfile, useSessionInfo } from "@/lib/api/hooks";

/** Below this, the guess about what the data is about is shown as a question instead. */
const CONFIDENT = 0.5;

/** The overview: what the data is, what was tidied, what stands out, and the charts. */
export function SessionOverview({ sessionId }: { sessionId: string }) {
  const info = useSessionInfo(sessionId);
  const profile = useProfile(sessionId);
  const context = useDataContext(sessionId);
  const [editing, setEditing] = useState(false);

  const error = info.error ?? profile.error ?? context.error;
  if (error) {
    return (
      <div className="flex flex-col gap-4">
        <h1 className="text-3xl font-bold tracking-tight">This analysis could not be opened</h1>
        <p role="alert" className="text-ink-muted">
          {error.message}
        </p>
        <Link href="/" className={buttonVariants({ className: "self-start" })}>
          Upload a file
        </Link>
      </div>
    );
  }

  if (!info.data || !profile.data || !context.data) {
    return (
      <ReadingProgress
        steps={[
          { label: "Opening the file", done: !!info.data },
          { label: "Reading every column", done: !!profile.data },
          { label: "Working out what the data is about", done: !!context.data },
        ]}
      />
    );
  }

  const ctx = context.data.context;
  const unsure = !ctx.confirmed && (ctx.domain === "general" || ctx.confidence < CONFIDENT);
  const figure = keyFigure(profile.data, ctx);

  return (
    <div className="flex flex-col gap-10">
      <header className="flex flex-col gap-3">
        <Link
          href="/"
          className="self-start text-sm text-ink-muted underline-offset-4 hover:underline"
        >
          Upload another file
        </Link>
        <p className="text-sm break-all text-ink-muted">{info.data.filename}</p>
        <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
          <h1 className="text-3xl font-bold tracking-tight text-balance sm:text-4xl">
            {storyTitle(ctx)}
          </h1>
          {!editing && !unsure && (
            <Button variant="ghost" size="sm" onClick={() => setEditing(true)}>
              Not right? Change
            </Button>
          )}
        </div>
        <p className="max-w-3xl text-lg text-ink-muted">
          {storySentence(profile.data, ctx)}
          {figure && <> {figure}</>}
        </p>
        <div className="flex flex-wrap items-center gap-3 pt-1">
          <ReportLink sessionId={sessionId} />
          <span className="text-sm text-ink-muted">
            Of what is on screen, with your choices below.
          </span>
        </div>
      </header>

      {(editing || unsure) && (
        <ContextEditor
          sessionId={sessionId}
          data={context.data}
          prompt={
            unsure
              ? "We could not tell what this data is about. Pick the closest match."
              : undefined
          }
          onDone={() => setEditing(false)}
        />
      )}

      <TidyNotes sessionId={sessionId} profile={profile.data} />

      <AnalysisSection sessionId={sessionId} totalRows={profile.data.rows} />

      <details className="group border-t border-rule pt-4">
        <summary className="flex cursor-pointer list-none items-center gap-2 font-semibold">
          <ChevronRight aria-hidden className="size-4 transition-transform group-open:rotate-90" />
          See how each column was read
        </summary>
        <div className="pt-4">
          <ColumnTable sessionId={sessionId} columns={profile.data.column_details} />
        </div>
      </details>

      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-rule pt-4">
        <DeleteSessionButton sessionId={sessionId} />
        <p className="text-sm text-ink-muted">This file is deleted automatically after 24 hours.</p>
      </div>
    </div>
  );
}
