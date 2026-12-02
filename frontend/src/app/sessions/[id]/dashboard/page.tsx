import { Suspense } from "react";

import { DashboardPage } from "@/components/session/pages/dashboard-page";

export const metadata = { title: "Dashboard" };

export default function Page({ params }: PageProps<"/sessions/[id]/dashboard">) {
  return (
    <Suspense fallback={null}>
      {params.then(({ id }) => (
        <DashboardPage sessionId={id} />
      ))}
    </Suspense>
  );
}
