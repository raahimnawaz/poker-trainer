import { diverging, signedPct } from "./api";
import { CardChip } from "./components/CardChip";

/**
 * Every token, tile state, and chart colour on one page.
 *
 * Reviewing the palette here rather than hand by hand is what makes contrast
 * failures and gold overuse obvious. It is also the page to re-check after
 * changing any token.
 */
export function Styleguide({ onBack }: { onBack: () => void }) {
  return (
    <div style={{ maxWidth: 1000, margin: "0 auto", padding: "var(--s-6) var(--s-4) var(--s-12)" }}>
      <header style={{ display: "flex", alignItems: "baseline", gap: "var(--s-3)", marginBottom: "var(--s-6)" }}>
        <h1 style={{ margin: 0, fontSize: "var(--t-20)", fontWeight: 650 }}>Styleguide</h1>
        <button style={{ marginLeft: "auto" }} onClick={onBack}>back to dashboard</button>
      </header>

      <Section
        title="Backdrop — black on black"
        note="A tonal suit monogram under a single off-white key light, drawn by <Backdrop />. The suits sit a hair off the ground so they read as texture rather than pattern. It replaced three coloured washes (gold, blue, red), which put brand colour behind every panel and competed with the data — the only thing on this page allowed to be coloured."
      >
        <Swatches items={["--bg-base", "--monogram"]} />
      </Section>

      <Section
        title="Colour discipline"
        note="Colour is reserved for the two marks where it IS the encoding: the runout heat map and the equity curve. A number's sign already says which way it points, so tile values, the best/worst lists, and the crushing/crushed readouts are ink. The verdict keeps its colour because it is a binary alert, and gold keeps the one hero figure per band."
      >
        <div style={{ display: "flex", gap: "var(--s-4)", flexWrap: "wrap", alignItems: "center" }}>
          <span className="tile-value" style={{ fontSize: "var(--t-20)" }}>+2.1</span>
          <span className="muted" style={{ fontSize: "var(--t-12)" }}>ink — the sign carries it</span>
          <span style={{
            width: 26, height: 26, borderRadius: "var(--r-cell)",
            background: diverging(0.8), display: "inline-block",
          }} />
          <span className="muted" style={{ fontSize: "var(--t-12)" }}>colour — it is the encoding</span>
        </div>
      </Section>

      <Section title="Surfaces" note="Elevation is a lighter surface plus a lighter top edge. No shadows — they are invisible on black.">
        <Swatches items={["--bg-base", "--bg-surface", "--bg-raised", "--bg-overlay"]} />
      </Section>

      <Section title="Hairlines">
        <Swatches items={["--line-subtle", "--line", "--line-strong"]} />
      </Section>

      <Section title="Silver — carries all the text">
        <Swatches items={["--text-primary", "--text-secondary", "--text-muted"]} />
      </Section>

      <Section title="Gold — chrome only" note="One hero figure per band. If every number is gold, no number is.">
        <Swatches items={["--gold-bright", "--gold", "--gold-dim"]} />
        <div className="hero-value" style={{ marginTop: "var(--s-3)" }}>26.0%</div>
        <div className="muted" style={{ fontSize: "var(--t-12)" }}>the only element at 44px on any screen</div>
      </Section>

      <Section
        title="Diverging scale — the only data colours"
        note="Validated against this surface: lightness band, chroma floor, contrast, and CVD separation ΔE 27.8 under protanopia. Rose/emerald was rejected on measurement — red/green scored 12.0."
      >
        <div style={{ display: "flex", alignItems: "center", gap: "var(--s-2)", marginTop: "var(--s-2)" }}>
          {[-1, -0.75, -0.5, -0.25, 0, 0.25, 0.5, 0.75, 1].map((t) => (
            <div key={t} style={{ textAlign: "center" }}>
              <div style={{
                width: 56, height: 34, background: diverging(t),
                borderRadius: "var(--r-cell)",
              }} />
              <div className="muted num" style={{ fontSize: 10, marginTop: 2 }}>{signedPct(t * 0.4, 0)}</div>
            </div>
          ))}
        </div>
      </Section>

      <Section
        title="Suits — identity, on card chips only"
        note="A four-colour deck cuts misreads, so all four are kept — but pulled right down in chroma to sit inside the monochrome scheme: enough hue to tell them apart, not enough to read as a data colour. Deliberately absent from the heat map, where fill already encodes magnitude."
      >
        <div style={{ display: "flex", gap: "var(--s-2)" }}>
          {["As", "Kh", "Qd", "Jc"].map((c) => <CardChip key={c} card={c} size="lg" />)}
        </div>
      </Section>

      <Section
        title="Glass — chrome only"
        note="Technique from the open-source iOS 26 recreations: blurred saturated backdrop, specular edge, SVG displacement on the edge ring. Two adaptations — the glass is dark rather than white, so text contrast survives; and it never sits behind dense data, only behind chrome."
      >
        <div style={{ display: "flex", gap: "var(--s-3)", flexWrap: "wrap" }}>
          <div className="glass glass-interactive" style={{ padding: "var(--s-4)", borderRadius: 10, width: 240 }}>
            <div className="band-label">glass panel</div>
            <div className="tile-value" style={{ fontSize: "var(--t-28)" }}>26.0%</div>
            <div className="muted" style={{ fontSize: "var(--t-12)" }}>hover me</div>
          </div>
          <div className="solid" style={{
            padding: "var(--s-4)", borderRadius: 10, width: 240,
            border: "1px solid var(--line-subtle)", borderTopColor: "var(--line)",
          }}>
            <div className="band-label">solid — under data</div>
            <div className="tile-value" style={{ fontSize: "var(--t-28)" }}>26.0%</div>
            <div className="muted" style={{ fontSize: "var(--t-12)" }}>opaque, never blurred</div>
          </div>
        </div>
      </Section>

      <Section
        title="Type — Space Grotesk, JetBrains Mono"
        note="Space Grotesk for the interface: flat-cut terminals, tight apertures, squared bowls — that is what sharper means typographically. JetBrains Mono for figures; it was drawn for reading numerals. Both ship tabular figures and a slashed zero, both self-hosted via Fontsource. Display figures go in the mono so columns align absolutely; numbers inside sentences stay in the sans, because switching face mid-sentence reads as a typo."
      >
        <div className="hero-value" style={{ fontSize: "var(--t-28)" }}>0123456789 · 26.0%</div>
        <div className="muted" style={{ fontSize: "var(--t-12)", marginBottom: "var(--s-3)" }}>
          JetBrains Mono — slashed zero, tabular
        </div>
        {[
          ["--t-44", "44 hero"], ["--t-28", "28"], ["--t-20", "20"],
          ["--t-16", "16"], ["--t-14", "14 body"], ["--t-12", "12"], ["--t-11", "11 label"],
        ].map(([v, l]) => (
          <div key={v} className="num" style={{ fontSize: `var(${v})`, lineHeight: 1.3 }}>
            {l} — 0123456789
          </div>
        ))}
      </Section>

      <Section
        title="Measured contrast on the glass surface"
        note="Translucency is where a dark UI quietly loses legibility, so these are measured rather than assumed. --text-muted was #6b7280 at 3.95:1 and failed; it is now #7d8593."
      >
        <table className="num" style={{ borderCollapse: "collapse", fontSize: "var(--t-12)" }}>
          <tbody>
            {[["primary", "15.16"], ["secondary", "8.27"], ["muted", "4.92"], ["gold hero", "11.35"]]
              .map(([k, v]) => (
                <tr key={k}>
                  <td className="secondary" style={{ padding: "2px 16px 2px 0" }}>{k}</td>
                  <td style={{ color: "var(--pos)" }}>{v} : 1</td>
                </tr>
              ))}
          </tbody>
        </table>
      </Section>

      <Section title="Badges and tiles">
        <div style={{ display: "flex", gap: "var(--s-2)", flexWrap: "wrap", alignItems: "center" }}>
          <span className="badge">exact</span>
          <span className="badge">sampled <span className="num">±0.42%</span></span>
          <span className="badge">model</span>
        </div>
      </Section>
    </div>
  );
}

function Section({ title, note, children }: {
  title: string; note?: string; children: React.ReactNode;
}) {
  return (
    <section className="panel" style={{ padding: "var(--s-4)", marginBottom: "var(--s-3)" }}>
      <div className="band-label">{title}</div>
      {note && (
        <p className="muted" style={{ fontSize: "var(--t-12)", margin: "4px 0 var(--s-3)", maxWidth: 720 }}>
          {note}
        </p>
      )}
      {children}
    </section>
  );
}

function Swatches({ items }: { items: string[] }) {
  return (
    <div style={{ display: "flex", gap: "var(--s-2)", flexWrap: "wrap", marginTop: "var(--s-2)" }}>
      {items.map((v) => (
        <div key={v} style={{ width: 132 }}>
          <div style={{
            height: 40, background: `var(${v})`,
            border: "1px solid var(--line)", borderRadius: "var(--r-ctrl)",
          }} />
          <div className="muted" style={{ fontSize: 10, marginTop: 3 }}>{v}</div>
        </div>
      ))}
    </div>
  );
}
