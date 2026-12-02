import { Suspense } from "react";

import { ReportPage } from "@/components/session/pages/report-page";

export const metadata = { title: "Report" };

export default function Page({ params }: PageProps<"/sessions/[id]/report">) {
  return (
    <Suspense fallback={null}>
      {params.then(({ id }) => (
        <ReportPage sessionId={id} />
      ))}
    </Suspense>
  );
}
