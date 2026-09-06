/**
 * The SVG displacement filter the glass edges refract through.
 *
 * Rendered once, hidden, and referenced from CSS as `filter: url(#glass-refract)`.
 * Low-frequency turbulence with a small scale: enough to bend the edge
 * highlight so it reads as a thick material rather than a border, without
 * visibly wobbling straight lines.
 *
 * Deliberately applied to the 1px edge ring only. Displacing the whole panel
 * would smear the numbers sitting on it, which is the trade this dashboard
 * never makes.
 */
export function GlassFilter() {
  return (
    <svg aria-hidden="true" focusable="false"
         style={{ position: "absolute", width: 0, height: 0, pointerEvents: "none" }}>
      <defs>
        <filter id="glass-refract" x="-20%" y="-20%" width="140%" height="140%"
                colorInterpolationFilters="sRGB">
          <feTurbulence type="fractalNoise" baseFrequency="0.008 0.014"
                        numOctaves={2} seed={11} result="noise" />
          <feGaussianBlur in="noise" stdDeviation="1.4" result="soft" />
          <feDisplacementMap in="SourceGraphic" in2="soft" scale="7"
                             xChannelSelector="R" yChannelSelector="G" />
        </filter>
      </defs>
    </svg>
  );
}
