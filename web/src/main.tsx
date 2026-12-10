import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

// Self-hosted via Fontsource: no font CDN, no layout shift on first paint.
import "@fontsource/space-grotesk/400.css";
import "@fontsource/space-grotesk/500.css";
import "@fontsource/space-grotesk/600.css";
import "@fontsource/space-grotesk/700.css";
import "@fontsource-variable/jetbrains-mono";
import "@fontsource-variable/inter";
// candidates for the font switcher (prefs.ts); drop the losers once one is picked
import "@fontsource-variable/sora";
import "@fontsource/ibm-plex-mono/400.css";
import "@fontsource/ibm-plex-mono/600.css";
import "@fontsource-variable/manrope";
import "@fontsource/dm-mono/400.css";
import "@fontsource/dm-mono/500.css";
import "@fontsource-variable/outfit";
import "@fontsource-variable/geist-mono";
import "@fontsource/cinzel/600.css";
import "@fontsource/cinzel/700.css";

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
