import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "maplibre-gl/dist/maplibre-gl.css";
import "./app/styles.css";
import { MissionMapPage } from "./pages/MissionMapPage";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <MissionMapPage />
  </StrictMode>
);
