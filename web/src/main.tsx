import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

// Self-hosted via Fontsource: no font CDN, no layout shift on first paint.
import "@fontsource/space-grotesk/400.css";
import "@fontsource/space-grotesk/500.css";
import "@fontsource/space-grotesk/600.css";
import "@fontsource/space-grotesk/700.css";
import "@fontsource-variable/jetbrains-mono";
import "@fontsource-variable/inter";

import "./tokens.css";
import "./glass.css";
import "./table.css";
import App from "./App";
import { applySavedLook } from "./prefs";
import { Backdrop } from "./components/Backdrop";
import { GlassFilter } from "./components/GlassFilter";

applySavedLook();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Backdrop />
    <GlassFilter />
    <App />
  </StrictMode>
);
