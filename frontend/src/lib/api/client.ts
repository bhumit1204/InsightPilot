/**
 * Typed access to the InsightPilot backend.
 *
 * Types come from `schema.ts`, which is generated from the backend's OpenAPI schema
 * (`npm run api:types`), so a renamed field in Python becomes a type error here.
 */
import createClient from "openapi-fetch";

import type { components, paths } from "./schema";

type Schemas = components["schemas"];
export type SessionCreated = Schemas["SessionCreated"];
export type SessionInfo = Schemas["SessionInfo"];
export type SampleDataset = Schemas["SampleDataset"];
export type Profile = Schemas["Profile"];
export type ColumnProfile = Schemas["ColumnProfile"];
export type QualityWarning = Schemas["QualityWarning"];
export type CleanRequest = Schemas["CleanRequest"];
export type CleanResult = Schemas["CleanResult"];
export type CleanLog = Schemas["CleanLog"];
export type DataContext = Schemas["DataContext"];
export type ContextOptions = Schemas["ContextOptions"];
export type ContextResponse = Schemas["ContextResponse"];
export type ContextUpdate = Schemas["ContextUpdate"];
export type Analysis = Schemas["Analysis"];
export type ChartSpec = Schemas["ChartSpec"];
export type ChartSeries = Schemas["ChartSeries"];
export type InsightCard = Schemas["InsightCard"];
export type Anomaly = Schemas["Anomaly"];
export type NewsResult = Schemas["NewsResult"];
export type Dashboard = Schemas["Dashboard"];
export type Tile = Schemas["Tile"];
export type TileRender = Schemas["TileRender"];
export type SavedDashboard = Schemas["SavedDashboard"];
export type ValueFormat = Schemas["ValueFormat"];
export type ViewState = Schemas["ViewState"];
export type Controls = Schemas["Controls"];
export type MeasureOption = Schemas["MeasureOption"];
export type Question = Schemas["Question"];
export type Answer = Schemas["Answer"];
export type QuestionOptions = Schemas["QuestionOptions"];
export type Suggestion = Schemas["Suggestion"];
export type ReportCover = Schemas["ReportCover"];
export type Focus = Schemas["Focus"];
export type FocusState = Schemas["FocusState"];
export type Interpretation = Schemas["Interpretation"];
export type Explanation = Schemas["Explanation"];
export type ExplainRequest = Schemas["ExplainRequest"];
export type RelatedNews = Schemas["RelatedNews"];
export type Forecast = Schemas["Forecast"];
export type ReportDocument = Schemas["ReportDocument"];

/** The user's choices, as sent to the server. Empty means "let the app decide". */
export type ViewParams = {
  measure?: string;
  how?: string;
  grain?: string;
  start?: string;
  end?: string;
  group?: string;
  filter?: string[]; // "region=South"
};

/** Used only until the server says its own limit (from /api/health). */
export const DEFAULT_MAX_UPLOAD_MB = 50;

/** CSV files above this size are gzipped in the browser before sending. */
const PACK_FROM_BYTES = 512 * 1024;

/**
 * A CSV packed with gzip, so a 30 MB file uploads as a few MB. The server unpacks it.
 * Browsers without CompressionStream send the file as it is.
 */
export async function packForUpload(file: File): Promise<{ body: Blob; name: string }> {
  const plainCsv = file.name.toLowerCase().endsWith(".csv");
  if (!plainCsv || file.size < PACK_FROM_BYTES || typeof CompressionStream === "undefined") {
    return { body: file, name: file.name };
  }
  try {
    const packed = file.stream().pipeThrough(new CompressionStream("gzip"));
    const body = await new Response(packed).blob();
    return { body, name: `${file.name}.gz` };
  } catch {
    return { body: file, name: file.name };
  }
}

export const API_URL = (
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"
).replace(/\/$/, "");

export const api = createClient<paths>({ baseUrl: API_URL });

/** Every failure, from the server or the network, is raised as one of these. */
export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly details?: unknown;

  constructor(
    code: string,
    message: string,
    status: number,
    details?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.details = details;
  }

  /** 4xx errors mean the request itself was wrong, so retrying will not help. */
  get isClientError() {
    return this.status >= 400 && this.status < 500;
  }
}

type ErrorShape = {
  error?: { code?: string; message?: string; details?: unknown };
};

function fromBody(body: unknown, status: number): ApiError {
  const error = (body as ErrorShape | undefined)?.error;
  if (error?.code && error.message) {
    return new ApiError(error.code, error.message, status, error.details);
  }
  return new ApiError(
    "HTTP_ERROR",
    `The server answered with status ${status}.`,
    status,
  );
}

function networkError(): ApiError {
  return new ApiError(
    "NETWORK_ERROR",
    `Can't reach the InsightPilot server at ${API_URL}. Check that the backend is running.`,
    0,
  );
}

type FetchResult<T> = { data?: T; error?: unknown; response: Response };

/** Turn an openapi-fetch result into data, or throw an ApiError. */
export async function unwrap<T>(request: Promise<FetchResult<T>>): Promise<T> {
  let result: FetchResult<T>;
  try {
    result = await request;
  } catch {
    throw networkError();
  }
  if (result.error !== undefined || !result.response.ok) {
    throw fromBody(result.error, result.response.status);
  }
  return result.data as T;
}

/**
 * Upload a CSV with progress updates (fetch cannot report upload progress, XHR can).
 * `onProgress` receives a number from 0 to 1.
 */
export async function uploadCsv(
  file: File,
  onProgress?: (fraction: number) => void,
  signal?: AbortSignal,
): Promise<SessionCreated> {
  const { body, name } = await packForUpload(file);
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_URL}/api/sessions`);
    xhr.responseType = "json";

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress?.(event.loaded / event.total);
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        onProgress?.(1);
        resolve(xhr.response as SessionCreated);
      } else {
        reject(fromBody(xhr.response, xhr.status));
      }
    };
    xhr.onerror = () => reject(networkError());
    xhr.onabort = () => reject(new ApiError("ABORTED", "Upload cancelled.", 0));

    signal?.addEventListener("abort", () => xhr.abort(), { once: true });

    const form = new FormData();
    form.append("file", body, name);
    xhr.send(form);
  });
}

/** Turn the report the user wrote into a PDF and save it. Returns the file name. */
export async function downloadReportPdf(
  sessionId: string,
  document: ReportDocument,
): Promise<string> {
  let response: Response;
  try {
    response = await fetch(
      `${API_URL}/api/sessions/${sessionId}/report-document/pdf`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(document),
      },
    );
  } catch {
    throw networkError();
  }
  if (!response.ok) {
    const body = await response.json().catch(() => undefined);
    throw fromBody(body, response.status);
  }
  const blob = await response.blob();
  const header = response.headers.get("Content-Disposition") ?? "";
  const match = /filename\*=UTF-8''([^;]+)/.exec(header);
  const name = match ? decodeURIComponent(match[1]) : "report.pdf";
  const url = URL.createObjectURL(blob);
  const link = window.document.createElement("a");
  link.href = url;
  link.download = name;
  window.document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
  return name;
}
