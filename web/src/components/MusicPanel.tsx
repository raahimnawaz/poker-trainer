import { useState } from "react";

/**
 * Music while you play: a Spotify or SoundCloud player in a corner panel.
 *
 * Both are the services' own embeds, so there is no developer account or
 * sign-in to set up here. Signed in to Spotify in this browser, the Spotify
 * player plays whole tracks; otherwise it plays previews. The panel hides
 * rather than unmounts, so closing it does not stop the music.
 */
const DEFAULT = "https://open.spotify.com/playlist/0ZL8wqop3pftQB9Akm7e09";
const KEY = "music-url";

/** A link someone pasted, turned into the player URL for its service. */
function embedFor(link: string): string | null {
  let u: URL;
  try { u = new URL(link.trim()); } catch { return null; }
  if (u.hostname === "open.spotify.com") {
    // /playlist/ID, /album/ID, /track/ID, /intl-xx/track/ID, or already /embed/...
    const m = u.pathname.match(/(playlist|album|track|artist|show|episode)\/([A-Za-z0-9]+)/);
    return m ? `https://open.spotify.com/embed/${m[1]}/${m[2]}?theme=0` : null;
  }
  if (u.hostname.endsWith("soundcloud.com") && u.hostname !== "w.soundcloud.com") {
    const target = `https://soundcloud.com${u.pathname}`;
    return `https://w.soundcloud.com/player/?url=${encodeURIComponent(target)}`
      + "&color=%23d4af37&auto_play=false&hide_related=true&show_comments=false"
      + "&show_user=true&show_reposts=false&visual=false";
  }
  return null;
}

function saved(): string {
  try { return localStorage.getItem(KEY) || DEFAULT; } catch { return DEFAULT; }
}

export function MusicPanel() {
  const [open, setOpen] = useState(false);
  const [link, setLink] = useState(saved);
  const [draft, setDraft] = useState(link);
  const [bad, setBad] = useState(false);
  // the player only loads once the panel is first opened: no third-party
  // requests from a page that never asked for music
  const [loaded, setLoaded] = useState(false);
  const src = embedFor(link);
  const spotify = src?.startsWith("https://open.spotify.com");

  const apply = () => {
    if (!embedFor(draft)) { setBad(true); return; }
    setBad(false);
    setLink(draft.trim());
    try { localStorage.setItem(KEY, draft.trim()); } catch { /* private mode */ }
  };

  return (
    <>
      <button className="music-btn" aria-expanded={open}
              onClick={() => { setOpen((o) => !o); setLoaded(true); }}
              style={{ borderColor: open ? "var(--gold)" : undefined }}>
        <span aria-hidden>♫</span> music
      </button>
      <div className="music-panel panel glass" data-open={open} aria-hidden={!open}>
        <form className="music-head" onSubmit={(e) => { e.preventDefault(); apply(); }}>
          <input value={draft} onChange={(e) => { setDraft(e.target.value); setBad(false); }}
                 placeholder="paste a Spotify or SoundCloud link"
                 aria-label="Spotify or SoundCloud link" aria-invalid={bad}
                 style={{ borderColor: bad ? "var(--neg)" : undefined }} />
          <button type="submit" style={{ fontSize: "var(--t-12)" }}>load</button>
        </form>
        {bad && <div className="muted" style={{ fontSize: "var(--t-11)", marginBottom: 6 }}>
          that is not a Spotify or SoundCloud link</div>}
        {loaded && src && (
          <iframe key={src} src={src} height={spotify ? 352 : 300} loading="lazy"
                  title="music player"
                  allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture" />
        )}
      </div>
    </>
  );
}
