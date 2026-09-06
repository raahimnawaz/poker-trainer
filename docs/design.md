# Design notes

Direction: **black, silver, gold, clean lines, bright accents.** The failure mode
of that palette is Vegas kitsch, so the discipline is borrowed rather than
invented: hierarchy through de-emphasis (Refactoring UI), dense-data spacing and
dark-theme elevation (IBM Carbon), data-ink ratio (Tufte), recognition over
recall and visibility of system status (Nielsen).

All tokens live in `web/src/tokens.css`. Nothing else hardcodes a colour, and
`/styleguide` (the button in the header) renders every token on one page.

## The rule that keeps it from going gaudy

**Gold is chrome.** It marks one hero figure per band and nothing else. If every
number is gold, no number is. The 44px equity figure is the only element at that
size on any screen.

## Colour was computed, not chosen

The heat map is a diverging scale, and the first instinct was rose to emerald --
green for good, red for bad, the poker convention. That is red/green, the single
most common colourblind failure in charts, so it was measured rather than
assumed:

| Candidate | CVD separation (OKLab ΔE) | Verdict |
|---|---|---|
| rose `#F43F5E` / emerald `#34D399` | **12.0** deutan | rejected |
| blue `#3B82F6` / red `#DC3B41` | **27.8** protan | shipped |

Both also failed the dark-mode lightness band on their first values; the shipped
steps were tuned until all checks passed against this app's own surface
(`#0b0c0e`): lightness band, chroma floor, contrast, CVD separation.

Neutral midpoint is a desaturated slate, never a hue -- and never yellow, which
would collide with the brand gold.

**The scale is normalised symmetrically about zero**, so the neutral midpoint is
genuinely "this card changes nothing". A diverging scale whose middle is not the
meaningful zero is just a misleading two-colour ramp.

## Channel separation

Once red and blue belong to the data, suit colour and EV colour compete for the
same channel. The resolution is per mark type:

* **Card chips** encode identity only, so they carry the four-colour deck
  (spade silver, heart red, diamond blue, club green). Four-colour decks cut
  misreads at dashboard density.
* **Heat map cells** encode magnitude, so fill is the diverging scale and the
  suit is carried by the row's glyph, never by the cell.

No mark ever carries two variables in one channel.

Outs get a **gold ring in addition to their fill**, so they are never identified
by colour alone.

## Details that matter more than they look

* **Tabular figures on every changing number.** Proportional digits make a live
  dashboard jitter as digit widths swap. Highest impact per line of CSS on the
  whole screen.
* **No shadows.** Elevation on near-black is a lighter surface plus a lighter
  top border -- a light source above. Shadows are invisible on black.
* **Never pure `#000`.** It haloes against bright text; the base is `#0b0c0e`.
* **`min-height`, not `height`, on body.** `height: 100%` pins the page to one
  viewport and silently clips a dashboard taller than the screen.
* **Blocking is shown by degree.** Holding `As Kd` leaves three of six `AA`
  combos and two of four `AKs`. An earlier binary fade greyed both cells out
  entirely, overstating what your cards remove; cells now fade in proportion to
  the fraction actually blocked.
* **The exact/sampled badge is always visible, never a tooltip.** Status you
  have to hover for is status you do not have.
