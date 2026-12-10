import { useEffect, useState } from "react";
import type { TableState } from "../api";

/** Equity you need to call, from the price alone. Null when nothing is owed. */
export function need(s: TableState): number | null {
  return s.to_call > 0 ? s.to_call / (s.pot + s.to_call) : null;
}

export function verdictColour(v: string): string {
  return v === "optimal" ? "var(--pos)" : v === "mistake" ? "var(--neg)" : "var(--text-muted)";
}

/** Keep the drawer's open state across reloads; a per-viewer convenience only. */
export function useDrawer(): [boolean, (v: boolean | ((o: boolean) => boolean)) => void] {
  const [open, setOpen] = useState(() => {
    try { return localStorage.getItem("dashboard-open") === "1"; } catch { return false; }
  });
  useEffect(() => {
    try { localStorage.setItem("dashboard-open", open ? "1" : "0"); } catch { /* private mode */ }
  }, [open]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      // Escape closes from anywhere; D is a letter, so not while typing.
      if (e.key === "Escape") { setOpen(false); return; }
      const t = e.target as HTMLElement;
      if (t.tagName === "INPUT" || t.tagName === "TEXTAREA") return;
      if ((e.key === "d" || e.key === "D") && !e.metaKey && !e.ctrlKey) setOpen((o) => !o);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  return [open, setOpen];
}
