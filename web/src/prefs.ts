import { useEffect, useState } from "react";

/**
 * Look preferences: card face, card back, and the font pairing.
 *
 * Each is written to an attribute on <html> so the CSS can switch on it
 * (html[data-face], [data-deck], [data-font]), and kept in localStorage as a
 * per-viewer convenience. Storage can be unavailable (private mode), so every
 * access is guarded and the defaults always render.
 */

export const FACES = ["ivory", "black"] as const;
export const DECKS = ["red", "black"] as const;
export const FONTS = {
  grotesk: "Space Grotesk + JetBrains Mono",
  sora: "Sora + IBM Plex Mono",
  manrope: "Manrope + DM Mono",
  outfit: "Outfit + Geist Mono",
  cinzel: "Cinzel titles + Manrope",
} as const;

export type Face = (typeof FACES)[number];
export type Deck = (typeof DECKS)[number];
export type Font = keyof typeof FONTS;

function read<T extends string>(key: string, allowed: readonly T[], fallback: T): T {
  try {
    const v = localStorage.getItem(key) as T | null;
    return v && allowed.includes(v) ? v : fallback;
  } catch {
    return fallback;
  }
}

function usePref<T extends string>(key: string, attr: string,
                                   allowed: readonly T[], fallback: T) {
  const [value, setValue] = useState<T>(() => read(key, allowed, fallback));
  useEffect(() => {
    document.documentElement.dataset[attr] = value;
    try { localStorage.setItem(key, value); } catch { /* private mode */ }
  }, [key, attr, value]);
  return [value, setValue] as const;
}

export function useLook() {
  const [face, setFace] = usePref<Face>("card-face", "face", FACES, "ivory");
  const [deck, setDeck] = usePref<Deck>("card-deck", "deck", DECKS, "red");
  const [font, setFont] = usePref<Font>("font", "font",
                                        Object.keys(FONTS) as Font[], "grotesk");
  return { face, setFace, deck, setDeck, font, setFont };
}

/** Apply saved choices before the first render, so the page never flashes
 *  the defaults. Imported for its side effect in main.tsx. */
export function applySavedLook(): void {
  const root = document.documentElement.dataset;
  root.face = read("card-face", FACES, "ivory");
  root.deck = read("card-deck", DECKS, "red");
  root.font = read("font", Object.keys(FONTS) as Font[], "grotesk");
}
