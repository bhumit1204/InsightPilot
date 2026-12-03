"use client";

import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useState } from "react";

import {
  api,
  type CleanRequest,
  type ContextResponse,
  type ContextUpdate,
  type Profile,
  type Focus,
  type Question,
  type ReportDocument,
  type Dashboard,
  type ExplainRequest,
  type SavedDashboard,
  type Tile,
  unwrap,
  type ViewParams,
  uploadCsv,
} from "./client";

/** One place for cache keys, so updates and invalidations always hit the right entry. */
export const queryKeys = {
  health: ["health"] as const,
  samples: ["samples"] as const,
  session: (id: string) => ["session", id] as const,
  info: (id: string) => ["session", id, "info"] as const,
  profile: (id: string) => ["session", id, "profile"] as const,
  context: (id: string) => ["session", id, "context"] as const,
  cleanLog: (id: string) => ["session", id, "clean-log"] as const,
  analysis: (id: string) => ["session", id, "analysis"] as const,
  view: (id: string, view: ViewParams) =>
    ["session", id, "analysis", view] as const,
  questions: (id: string) => ["session", id, "questions"] as const,
  dashboard: (id: string) => ["session", id, "dashboard"] as const,
  tiles: (id: string) => ["session", id, "tiles"] as const,
  report: (id: string) => ["session", id, "report-document"] as const,
  focus: (id: string) => ["session", id, "focus"] as const,
  news: (id: string, start: string, end: string, focus?: string | null) =>
    ["session", id, "news", start, end, focus ?? ""] as const,
};

const path = (sessionId: string) => ({
  params: { path: { session_id: sessionId } },
});

export function useHealth() {
  return useQuery({
    queryKey: queryKeys.health,
    queryFn: () => unwrap(api.GET("/api/health")),
    retry: false,
    refetchInterval: 30_000,
  });
}

export function useSamples() {
  return useQuery({
    queryKey: queryKeys.samples,
    queryFn: () => unwrap(api.GET("/api/samples")),
    staleTime: Infinity, // the list only changes when the server is redeployed
  });
}

export function useStartFromSample() {
  return useMutation({
    mutationFn: (key: string) =>
      unwrap(
        api.POST("/api/samples/{key}/sessions", { params: { path: { key } } }),
      ),
  });
}

export function useUploadCsv() {
  const [progress, setProgress] = useState(0);
  const mutation = useMutation({
    mutationFn: (file: File) => {
      setProgress(0);
      return uploadCsv(file, setProgress);
    },
  });
  return { ...mutation, progress };
}

export function useSessionInfo(sessionId: string) {
  return useQuery({
    queryKey: queryKeys.info(sessionId),
    queryFn: () =>
      unwrap(api.GET("/api/sessions/{session_id}", path(sessionId))),
    staleTime: Infinity, // never changes after upload
  });
}

export function useProfile(sessionId: string) {
  return useQuery({
    queryKey: queryKeys.profile(sessionId),
    queryFn: () =>
      unwrap(api.GET("/api/sessions/{session_id}/profile", path(sessionId))),
  });
}

export function useDataContext(sessionId: string) {
  return useQuery({
    queryKey: queryKeys.context(sessionId),
    queryFn: () =>
      unwrap(api.GET("/api/sessions/{session_id}/context", path(sessionId))),
  });
}

export function useCleanLog(sessionId: string) {
  return useQuery({
    queryKey: queryKeys.cleanLog(sessionId),
    queryFn: () =>
      unwrap(api.GET("/api/sessions/{session_id}/clean/log", path(sessionId))),
  });
}

/**
 * Charts and insights for one view of the data, worked out on the server.
 * While a new view loads, the previous one stays on screen instead of a blank page.
 */
export function useAnalysis(sessionId: string, view: ViewParams = {}) {
  return useQuery({
    queryKey: queryKeys.view(sessionId, view),
    queryFn: () =>
      unwrap(
        api.GET("/api/sessions/{session_id}/analysis", {
          params: { path: { session_id: sessionId }, query: view },
        }),
      ),
    placeholderData: keepPreviousData,
  });
}

/**
 * After the data changes, the context may change too (for example, a dropped metric),
 * and the charts are rebuilt from the new data.
 */
function useRefreshAfterCleaning(sessionId: string) {
  const client = useQueryClient();
  return (profile: Profile) => {
    client.setQueryData(queryKeys.profile(sessionId), profile);
    void client.invalidateQueries({ queryKey: queryKeys.context(sessionId) });
    void client.invalidateQueries({ queryKey: queryKeys.cleanLog(sessionId) });
    void client.invalidateQueries({ queryKey: queryKeys.analysis(sessionId) });
    void client.invalidateQueries({ queryKey: queryKeys.questions(sessionId) });
    void client.invalidateQueries({ queryKey: queryKeys.tiles(sessionId) });
  };
}

/** The saved dashboard, or a starter one made from the analysis. */
export function useDashboard(sessionId: string) {
  return useQuery({
    queryKey: queryKeys.dashboard(sessionId),
    queryFn: () =>
      unwrap(api.GET("/api/sessions/{session_id}/dashboard", path(sessionId))),
  });
}

/** Save the dashboard. The screen changes at once; the server's copy follows. */
export function useSaveDashboard(sessionId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (dashboard: Dashboard) =>
      unwrap(
        api.PUT("/api/sessions/{session_id}/dashboard", {
          ...path(sessionId),
          body: dashboard,
        }),
      ),
    onMutate: (dashboard) => {
      const previous = client.getQueryData<SavedDashboard>(
        queryKeys.dashboard(sessionId),
      );
      client.setQueryData<SavedDashboard>(queryKeys.dashboard(sessionId), {
        dashboard,
        notes: [],
      });
      return { previous };
    },
    onError: (_error, _dashboard, saved) => {
      if (saved?.previous)
        client.setQueryData(queryKeys.dashboard(sessionId), saved.previous);
    },
    onSuccess: (saved) =>
      client.setQueryData(queryKeys.dashboard(sessionId), saved),
  });
}

/** Throw the dashboard away and get the starter one back. */
export function useResetDashboard(sessionId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () =>
      unwrap(
        api.DELETE("/api/sessions/{session_id}/dashboard", path(sessionId)),
      ),
    onSuccess: (saved) =>
      client.setQueryData(queryKeys.dashboard(sessionId), saved),
  });
}

/** What the user said they need after upload ("unset" until they choose). */
export function useFocus(sessionId: string) {
  return useQuery({
    queryKey: queryKeys.focus(sessionId),
    queryFn: () =>
      unwrap(api.GET("/api/sessions/{session_id}/focus", path(sessionId))),
  });
}

/** Keep the user's focus. Every page that starts from the analysis is worked out again. */
export function useSaveFocus(sessionId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (focus: Focus) =>
      unwrap(
        api.PUT("/api/sessions/{session_id}/focus", {
          ...path(sessionId),
          body: focus,
        }),
      ),
    onSuccess: async (state) => {
      client.setQueryData(queryKeys.focus(sessionId), state);
      await Promise.all(
        [
          queryKeys.analysis(sessionId),
          queryKeys.dashboard(sessionId),
          queryKeys.tiles(sessionId),
          queryKeys.report(sessionId),
        ].map((queryKey) => client.invalidateQueries({ queryKey })),
      );
    },
  });
}

/**
 * Understand a request in plain words. The AI only fills in a form; the server checks it
 * and works out the result with its own code.
 */
export function useInterpret(sessionId: string) {
  return useMutation({
    mutationFn: (text: string) =>
      unwrap(
        api.POST("/api/sessions/{session_id}/interpret", {
          ...path(sessionId),
          body: { text },
        }),
      ),
  });
}

/** Plain words for facts the app found. Sent only when the user presses "Explain this". */
export function useExplain(sessionId: string) {
  return useMutation({
    mutationFn: (facts: ExplainRequest) =>
      unwrap(
        api.POST("/api/sessions/{session_id}/explain", {
          ...path(sessionId),
          body: facts,
        }),
      ),
  });
}

/** Which headlines might be connected to a change. */
export function useRelatedNews(sessionId: string) {
  return useMutation({
    mutationFn: (body: {
      about: string;
      headlines: { title: string; snippet?: string | null }[];
    }) =>
      unwrap(
        api.POST("/api/sessions/{session_id}/news/related", {
          ...path(sessionId),
          body,
        }),
      ),
  });
}

/** The next few months as a range. Kept with the analysis, so a new focus refreshes it. */
export function useForecast(sessionId: string) {
  return useQuery({
    queryKey: [...queryKeys.analysis(sessionId), "forecast"] as const,
    queryFn: () =>
      unwrap(api.GET("/api/sessions/{session_id}/forecast", path(sessionId))),
  });
}

/** The report being written, or a starter one made from the analysis. */
export function useReportDocument(sessionId: string) {
  return useQuery({
    queryKey: queryKeys.report(sessionId),
    queryFn: () =>
      unwrap(
        api.GET("/api/sessions/{session_id}/report-document", path(sessionId)),
      ),
    // The editor owns the text while it is open; refetching would only fight it.
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
}

/** Save the report. The editor already shows the change, so only the cache is updated. */
export function useSaveReportDocument(sessionId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (document: ReportDocument) =>
      unwrap(
        api.PUT("/api/sessions/{session_id}/report-document", {
          ...path(sessionId),
          body: document,
        }),
      ),
    onMutate: (document) =>
      client.setQueryData(queryKeys.report(sessionId), document),
  });
}

/** Throw the report away and get the starter one back. */
export function useResetReportDocument(sessionId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () =>
      unwrap(
        api.DELETE(
          "/api/sessions/{session_id}/report-document",
          path(sessionId),
        ),
      ),
    onSuccess: (document) =>
      client.setQueryData(queryKeys.report(sessionId), document),
  });
}

/** Add blocks (a chart, a heading, a paragraph) to the end of the report from anywhere. */
export function useAddToReport(sessionId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (blocks: Record<string, unknown>[]) => {
      const current = await client.fetchQuery({
        queryKey: queryKeys.report(sessionId),
        queryFn: () =>
          unwrap(
            api.GET(
              "/api/sessions/{session_id}/report-document",
              path(sessionId),
            ),
          ),
      });
      const content = Array.isArray(current.doc.content)
        ? current.doc.content
        : [];
      const next = {
        ...current,
        doc: { ...current.doc, content: [...content, ...blocks] },
      };
      return unwrap(
        api.PUT("/api/sessions/{session_id}/report-document", {
          ...path(sessionId),
          body: next,
        }),
      );
    },
    onSuccess: (document) =>
      client.setQueryData(queryKeys.report(sessionId), document),
  });
}

/**
 * One tile's chart or number. Its place on the grid is left out of the key, so moving or
 * resizing a tile never fetches it again.
 */
export function useTile(
  sessionId: string,
  tile: Tile,
  scope: { start?: string | null; end?: string | null; filters: string[] },
) {
  const what = {
    ...tile,
    x: undefined,
    y: undefined,
    w: undefined,
    h: undefined,
  };
  return useQuery({
    queryKey: [...queryKeys.tiles(sessionId), what, scope] as const,
    queryFn: () =>
      unwrap(
        api.POST("/api/sessions/{session_id}/tiles", {
          ...path(sessionId),
          body: { tile, ...scope },
        }),
      ),
    placeholderData: keepPreviousData,
  });
}

/** Ready-made questions for this data, and the periods questions can compare. */
export function useQuestions(sessionId: string) {
  return useQuery({
    queryKey: queryKeys.questions(sessionId),
    queryFn: () =>
      unwrap(api.GET("/api/sessions/{session_id}/questions", path(sessionId))),
  });
}

/**
 * Headlines from around an unusual stretch. Only fetched when asked for (enabled), since
 * the free news services allow a limited number of searches a day.
 */
export function useNews(
  sessionId: string,
  start: string,
  end: string,
  focus: string | null | undefined,
  enabled: boolean,
) {
  return useQuery({
    queryKey: queryKeys.news(sessionId, start, end, focus),
    queryFn: () =>
      unwrap(
        api.GET("/api/sessions/{session_id}/news", {
          params: {
            path: { session_id: sessionId },
            query: { start, end, ...(focus ? { focus } : {}) },
          },
        }),
      ),
    enabled,
    staleTime: Infinity, // news about the past does not change
    retry: false,
  });
}

/** Ask one question; the answer is a sentence and a chart. */
export function useAsk(sessionId: string) {
  return useMutation({
    mutationFn: (question: Question) =>
      unwrap(
        api.POST("/api/sessions/{session_id}/ask", {
          ...path(sessionId),
          body: question,
        }),
      ),
  });
}

export function useApplyFix(sessionId: string) {
  const refresh = useRefreshAfterCleaning(sessionId);
  return useMutation({
    mutationFn: (fix: CleanRequest) =>
      unwrap(
        api.POST("/api/sessions/{session_id}/clean", {
          ...path(sessionId),
          body: fix,
        }),
      ),
    onSuccess: (result) => refresh(result.profile),
  });
}

export function useResetCleaning(sessionId: string) {
  const refresh = useRefreshAfterCleaning(sessionId);
  return useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/sessions/{session_id}/clean/reset", path(sessionId)),
      ),
    onSuccess: refresh,
  });
}

export function useConfirmContext(sessionId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (update: ContextUpdate) =>
      unwrap(
        api.PUT("/api/sessions/{session_id}/context", {
          ...path(sessionId),
          body: update,
        }),
      ),
    onSuccess: (response: ContextResponse) => {
      client.setQueryData(queryKeys.context(sessionId), response);
      // A new main measure or region changes every chart.
      void client.invalidateQueries({
        queryKey: queryKeys.analysis(sessionId),
      });
      void client.invalidateQueries({
        queryKey: queryKeys.questions(sessionId),
      });
      void client.invalidateQueries({ queryKey: queryKeys.tiles(sessionId) });
    },
  });
}

export function useDeleteSession() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (sessionId: string) =>
      unwrap(api.DELETE("/api/sessions/{session_id}", path(sessionId))),
    onSuccess: (_data, sessionId) => {
      client.removeQueries({ queryKey: queryKeys.session(sessionId) });
    },
  });
}
