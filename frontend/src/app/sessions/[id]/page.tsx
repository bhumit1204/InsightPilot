import { Suspense } from "react";

import { SessionOverview } from "./session-overview";

export const metadata = { title: "Your data" };

export default function SessionPage({ params }: PageProps<"/sessions/[id]">) {
  return (
    <main className="mx-auto flex w-full max-w-6xl flex-col gap-8 px-4 py-10 sm:px-6">
      {/* The session ID is only known at request time, so it is read inside Suspense. */}
      <Suspense fallback={null}>
        {params.then(({ id }) => (
          <SessionOverview sessionId={id} />
        ))}
      </Suspense>
    </main>
  );
}
