import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, Navigate, RouterProvider } from "react-router-dom";
import "@/styles/index.css";
import { AppShell } from "@/components/app-shell";
import { AuthProvider, RequireRole } from "@/components/auth";
// The Ask page carries the A2UI renderer; load it only when it is opened.
const AskPage = lazy(() => import("@/pages/ask").then((m) => ({ default: m.AskPage })));
const SavedAnswersPage = lazy(() => import("@/pages/saved-answers").then((m) => ({ default: m.SavedAnswersPage })));
const SavedAnswerPage = lazy(() => import("@/pages/saved-answers").then((m) => ({ default: m.SavedAnswerPage })));
import { EpisodePage, EpisodesPage, PodcastsPage } from "@/pages/library";
import { ProcessingPage } from "@/pages/processing";
import { AccessLogPage } from "@/pages/access-log";
import { AnalysisPage, AnalysisProjectPage, ReviewPage } from "@/pages/analysis";
import { QuestionnairesPage } from "@/pages/questionnaires";

// The theme is applied before React renders so the first frame is right.
try {
  const theme = localStorage.getItem("yakhack-theme");
  if (theme === "light" || theme === "dark") document.documentElement.setAttribute("data-theme", theme);
} catch {
  /* storage unavailable */
}

const router = createBrowserRouter([
  {
    element: <AppShell />,
    children: [
      { index: true, element: <Navigate to="/ask" replace /> },
      { path: "ask", element: <Suspense fallback={null}><AskPage /></Suspense> },
      { path: "ask/saved", element: <Suspense fallback={null}><SavedAnswersPage /></Suspense> },
      { path: "ask/saved/:answerId", element: <Suspense fallback={null}><SavedAnswerPage /></Suspense> },
      { path: "podcasts", element: <PodcastsPage /> },
      { path: "podcasts/:podcast", element: <EpisodesPage /> },
      { path: "episodes/:episodeId", element: <EpisodePage /> },
      { path: "analysis", element: <AnalysisPage /> },
      { path: "analysis/:projectId", element: <AnalysisProjectPage /> },
      { path: "analysis/:projectId/review/:runId", element: <ReviewPage /> },
      { path: "questionnaires", element: <QuestionnairesPage /> },
      {
        path: "processing",
        element: (
          <RequireRole role="editor" fallback={<Navigate to="/ask" replace />}>
            <ProcessingPage />
          </RequireRole>
        ),
      },
      {
        path: "access-log",
        element: (
          <RequireRole role="admin" fallback={<Navigate to="/ask" replace />}>
            <AccessLogPage />
          </RequireRole>
        ),
      },
      { path: "*", element: <Navigate to="/ask" replace /> },
    ],
  },
]);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <AuthProvider onReturn={(path) => void router.navigate(path, { replace: true })}>
      <RouterProvider router={router} />
    </AuthProvider>
  </StrictMode>,
);
