"use client";

import { ColumnTable } from "@/components/session/column-table";
import { DeleteSessionButton } from "@/components/session/delete-session-button";
import { TidyNotes } from "@/components/session/tidy-notes";
import { useProfile, useSessionInfo } from "@/lib/api/hooks";
import { formatNumber } from "@/lib/format";

// The upload time is a moment, so it is shown in the visitor's own time zone.
const uploaded = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "numeric",
  minute: "2-digit",
});

/** Everything about the file itself: what was tidied, how each column was read, deleting it. */
export function DataPage({ sessionId }: { sessionId: string }) {
  const profile = useProfile(sessionId);
  const info = useSessionInfo(sessionId);
  if (!profile.data || !info.data) return null; // the shell only shows pages once both are in

  return (
    <div className="flex flex-col gap-10">
      <TidyNotes sessionId={sessionId} profile={profile.data} />

      <section aria-labelledby="columns" className="flex flex-col gap-3">
        <div>
          <h2 id="columns" className="text-lg font-bold">
            How each column was read
          </h2>
          <p className="text-sm text-ink-muted">
            {formatNumber(profile.data.rows)} rows and {profile.data.columns} columns. If a column
            was read as the wrong kind, change it here.
          </p>
        </div>
        <ColumnTable sessionId={sessionId} columns={profile.data.column_details} />
      </section>

      <section
        aria-labelledby="your-file"
        className="flex flex-col gap-3 rounded-lg border border-rule bg-surface p-4"
      >
        <h2 id="your-file" className="text-lg font-bold">
          Your file
        </h2>
        <p className="text-sm text-ink-muted">
          {info.data.filename}, uploaded {uploaded.format(new Date(info.data.created_at))}. It is
          deleted automatically after 24 hours, and its rows are never sent to an AI or news
          service.
        </p>
        <div className="self-start">
          <DeleteSessionButton sessionId={sessionId} />
        </div>
      </section>
    </div>
  );
}
