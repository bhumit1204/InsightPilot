import { Suspense } from "react";

import { OverviewPage } from "@/components/session/pages/overview-page";

export const metadata = { title: "Overview" };

export default function Page({ params }: PageProps<"/sessions/[id]">) {
  return (
    <Suspense fallback={null}>
      {params.then(({ id }) => (
        <OverviewPage sessionId={id} />
      ))}
    </Suspense>
  );
}
