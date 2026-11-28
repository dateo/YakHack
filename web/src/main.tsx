import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, Navigate, RouterProvider } from "react-router-dom";
import "@/styles/index.css";
import { AppShell } from "@/components/app-shell";
import { AskPage } from "@/pages/ask";
import { EpisodePage, EpisodesPage, PodcastsPage } from "@/pages/library";
import { ProcessingPage } from "@/pages/processing";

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
      { path: "ask", element: <AskPage /> },
      { path: "podcasts", element: <PodcastsPage /> },
      { path: "podcasts/:podcast", element: <EpisodesPage /> },
      { path: "episodes/:episodeId", element: <EpisodePage /> },
      { path: "processing", element: <ProcessingPage /> },
      { path: "*", element: <Navigate to="/ask" replace /> },
    ],
  },
]);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <RouterProvider router={router} />
  </StrictMode>,
);
