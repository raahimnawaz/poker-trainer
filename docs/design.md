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

## Liquid glass, adapted

Panels are glass. The technique follows the open-source iOS 26 recreations --
[nikdelvin/liquid-glass](https://github.com/nikdelvin/liquid-glass),
[archisvaze/liquid-glass](https://github.com/archisvaze/liquid-glass),
[dashersw/liquid-glass-js](https://github.com/dashersw/liquid-glass-js) -- which
all build the same three things: a blurred saturated backdrop, a specular
highlight on the light-facing edge, and an SVG displacement filter for edge
refraction. Implemented directly in `web/src/glass.css` rather than added as a
dependency: it is about forty lines, and a runtime library that reaches into the
DOM is not a trade worth making in a dashboard whose job is to be correct.

Two adaptations, both deliberate, because the stock recipe is built for photos
and wallpapers rather than for dense figures on near-black:

**The glass is dark, not white.** The usual recipe floats white at ~5% alpha.
On this surface that drops text contrast to nothing. Here the fill is the
surface colour at high opacity, so it still refracts what is behind it while
contrast is untouched.

**Glass goes on chrome only.** Panels, the header, the input bar. It never sits
behind the heat map cells, the equity curve, or a column of 10px figures.
Translucency under dense data trades legibility for decoration, and that is the
one trade this dashboard does not make. Tiles inside a glass panel carry
`.solid` and stay opaque -- nesting blur inside blur also compounds cost.

**Glass needs light behind it or it is just a dark box.** That is what the
backdrop is for -- see below.

Measured contrast on the resulting surface:

| role | ratio |
|---|---|
| `--text-primary` | 15.16 : 1 |
| `--text-secondary` | 8.27 : 1 |
| `--text-muted` | 4.92 : 1 |
| `--gold-bright` (hero) | 11.35 : 1 |

`--text-muted` was `#6b7280`, which measured **3.95:1** -- under the 4.5:1 that
normal text needs. It is now `#7d8593`. Translucency is exactly where a dark UI
loses legibility quietly, so these are measured, not assumed.

## The backdrop: black on black

A tonal suit monogram under a single off-white key light, drawn as a real SVG in
`web/src/components/Backdrop.tsx` rather than a data-URI background, so the
tile, the tint and the light can be tuned independently.

The suits sit a hair off the ground (`--monogram: #17191d` on `#0b0c0e`), so the
pattern registers as texture rather than as something you read past. One key
light, high and slightly left, plus a much weaker fill from below right so the
lower panels are not floating on dead black. The key light's position is why
every glass panel's specular highlight is on its top edge -- one light source,
consistently.

**This replaced three coloured ambient washes** (gold, blue, red). They gave the
glass plenty to refract, but they also put brand colour behind every panel and
competed with the only thing on this page that is allowed to be coloured.

## Colour discipline

Colour is reserved for the two marks where colour **is** the encoding: the
runout heat map and the equity distribution curve. Everywhere else it was doing
work the content already did.

| element | before | now |
|---|---|---|
| tile values (EV, MDF, SPR) | blue / red by sign | ink -- the `+` already says it |
| crushing / crushed readouts | blue / red | ink -- the words already say it |
| best / worst card lists | diverging fill | ink -- the list is already sorted |
| heat map cells | diverging fill | unchanged: colour is the data |
| equity curve bars | diverging fill | unchanged: colour is the data |
| CALL / FOLD verdict | blue / red | unchanged: a binary alert |
| hero equity figure | gold | unchanged: one per band |

Suits keep all four hues, because a four-colour deck genuinely cuts misreads,
but pulled right down in chroma so they read as tonal rather than as data.

## Type

**Space Grotesk** for the interface, **JetBrains Mono** for display figures,
both self-hosted through Fontsource so there is no font CDN dependency.

Space Grotesk has flat-cut terminals, tight apertures and squared bowls, which
is what "sharper" means typographically -- the previous choice, Geist, is a
softer and rounder geometric. JetBrains Mono was drawn for reading numerals and
its digits are unmistakable from one another. Both ship tabular figures and a
slashed zero, which is the reason to pick either for a dashboard. Inter Variable
remains the fallback and is no hardship -- it defaults to tabular figures,
unusually for a text face.

Display figures (`.hero-value`, `.tile-value`, grid and heat map cells) go in
the mono so columns align absolutely. Numbers inside sentences stay in the sans:
switching face mid-sentence reads as a typo.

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
