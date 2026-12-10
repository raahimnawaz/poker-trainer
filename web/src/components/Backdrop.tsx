/**
 * The page backdrop: a black-on-black suit monogram under a single soft light.
 *
 * Tonal, in the luxury-goods sense -- the suits are barely a shade off the
 * ground, so the pattern registers as texture rather than as decoration you
 * have to read past. Nothing here is a data colour, and nothing here competes
 * with a number.
 *
 * Built as a real SVG element rather than a data-URI background so the tile,
 * the tint and the light can be tuned independently, and so the light is a
 * single large gradient rather than something repeated per tile.
 *
 * Fixed, never scrolls, `pointer-events: none`. It exists to give the glass
 * panels something to refract.
 */
export function Backdrop() {
  return (
    <svg
      aria-hidden="true"
      focusable="false"
      style={{
        position: "fixed",
        inset: 0,
        width: "100%",
        height: "100%",
        // -1, not 0: a fixed element at z-index 0 paints above static
        // content in the same stacking context, which hid the header.
        zIndex: -1,
        pointerEvents: "none",
      }}
    >
      <defs>
        {/* One monogram tile: the four suits on a diamond lattice, alternating
            orientation so the repeat does not read as a grid. */}
        <pattern
          id="suit-monogram"
          width="132"
          height="132"
          patternUnits="userSpaceOnUse"
          patternTransform="rotate(12) scale(1)"
        >
          <g fill="var(--monogram)" fontFamily="serif" fontSize="30" textAnchor="middle">
            <text x="33" y="42">♠</text>
            <text x="99" y="42">♦</text>
            <text x="66" y="86">♣</text>
            <text x="0"  y="128">♥</text>
            <text x="132" y="128">♥</text>
          </g>
        </pattern>

        {/* The light. Off-white, high and slightly left, falling away fast --
            one source, so the specular edge on every glass panel is consistent
            with it. */}
        <radialGradient id="key-light" cx="34%" cy="2%" r="78%">
          <stop offset="0%" stopColor="var(--light-core)" />
          <stop offset="45%" stopColor="var(--light-mid)" />
          <stop offset="100%" stopColor="transparent" />
        </radialGradient>

        {/* Gloss: a broad diagonal sheen across the black, as on lacquer.
            Brightest in a narrow band, so it reads as a reflection rather
            than as the ground getting lighter. */}
        <linearGradient id="gloss" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="rgb(255 255 255 / 0)" />
          <stop offset="30%" stopColor="rgb(255 255 255 / 0.018)" />
          <stop offset="38%" stopColor="rgb(255 255 255 / 0.055)" />
          <stop offset="44%" stopColor="rgb(255 255 255 / 0.012)" />
          <stop offset="70%" stopColor="rgb(255 255 255 / 0)" />
          <stop offset="78%" stopColor="rgb(255 255 255 / 0.025)" />
          <stop offset="84%" stopColor="rgb(255 255 255 / 0)" />
        </linearGradient>

        {/* A second, much weaker fill from below right, so the lower panels are
            not floating on dead black. */}
        <radialGradient id="fill-light" cx="82%" cy="96%" r="60%">
          <stop offset="0%" stopColor="var(--light-fill)" />
          <stop offset="100%" stopColor="transparent" />
        </radialGradient>
      </defs>

      <rect width="100%" height="100%" fill="var(--bg-base)" />
      <rect width="100%" height="100%" fill="url(#suit-monogram)" />
      <rect width="100%" height="100%" fill="url(#fill-light)" />
      <rect width="100%" height="100%" fill="url(#key-light)" />
      <rect width="100%" height="100%" fill="url(#gloss)" />
    </svg>
  );
}
