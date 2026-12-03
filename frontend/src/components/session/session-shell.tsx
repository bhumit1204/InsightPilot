"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { type ReactNode, useState } from "react";

import { AskingProvider } from "@/components/analysis/asking";
import { ReportLink } from "@/components/analysis/report-link";
import { ContextEditor } from "@/components/session/context-editor";
import { storyTitle } from "@/components/session/data-story";
import { ReadingProgress } from "@/components/session/reading-progress";
import { SessionTabs } from "@/components/session/session-tabs";
import { Button, buttonVariants } from "@/components/ui/button";
import { ApiError } from "@/lib/api/client";
import { useDataContext, useProfile, useSessionInfo } from "@/lib/api/hooks";

/** Below this, the guess about what the data is about is shown as a question instead. */
const CONFIDENT = 0.5;

/**
 * Around every page of one file: its name, what it is about (with "Not right? Change"),
 * the PDF download, and the tabs. Pages render only once the file has been read.
 */
export function SessionShell({ sessionId, children }: { sessionId: string; children: ReactNode }) {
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
          {error instanceof ApiError && error.code === "SESSION_NOT_FOUND"
            ? "Uploads are kept for 24 hours, and on the free server they are also cleared when it restarts after a quiet spell. Upload the file again to carry on."
            : error.message}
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

  return (
    <AskingProvider sessionId={sessionId}>
      <div className="flex flex-col gap-6 pb-20 sm:pb-0">
        <header className="flex flex-col gap-3 print:gap-1">
          <Link
            href="/"
            className="inline-flex items-center gap-1 self-start text-sm print:hidden text-ink-muted underline-offset-4 hover:underline"
          >
            <ArrowLeft aria-hidden className="size-4" />
            Upload another file
          </Link>
          <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
            <div className="flex min-w-0 flex-col gap-1">
              <p className="text-sm break-all text-ink-muted">{info.data.filename}</p>
              <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                <h1 className="text-3xl font-bold tracking-tight text-balance">
                  {storyTitle(ctx)}
                </h1>
                {!editing && !unsure && (
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => setEditing(true)}
                    className="print:hidden"
                  >
                    Not right? Change
                  </Button>
                )}
              </div>
            </div>
            <div className="print:hidden">
              <ReportLink sessionId={sessionId} />
            </div>
          </div>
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
        </header>
        <SessionTabs sessionId={sessionId} />
        {children}
      </div>
    </AskingProvider>
  );
}
