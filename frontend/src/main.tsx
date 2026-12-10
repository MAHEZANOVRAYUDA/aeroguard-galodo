import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "maplibre-gl/dist/maplibre-gl.css";
import "./app/styles.css";
import { MissionMapPage } from "./pages/MissionMapPage";
import { ErrorBoundary } from "./shared/ui/ErrorBoundary";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ErrorBoundary fallbackTitle="Dasbor Web-GIS mengalami gangguan">
      <MissionMapPage />
    </ErrorBoundary>
  </StrictMode>
);
