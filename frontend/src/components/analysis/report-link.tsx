"use client";

import { FileDown } from "lucide-react";

import { buttonVariants } from "@/components/ui/button";
import { API_URL } from "@/lib/api/client";

import { useView } from "./use-view";

/** Download a PDF of what is on screen: the same choices go to the report. */
export function ReportLink({ sessionId }: { sessionId: string }) {
  const { view } = useView();
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(view)) {
    if (Array.isArray(value)) value.forEach((v) => params.append(key, v));
    else if (value) params.set(key, value);
  }
  const query = params.toString();
  const href = `${API_URL}/api/sessions/${sessionId}/report.pdf${query ? `?${query}` : ""}`;
  return (
    <a href={href} download className={buttonVariants({ variant: "secondary", size: "sm" })}>
      <FileDown aria-hidden className="size-4" />
      Download PDF report
    </a>
  );
}
