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
        note="A four-colour deck cuts misreads. Deliberately absent from the heat map, where fill already encodes magnitude: suit hue and EV hue on one mark would be two variables in one channel."
      >
        <div style={{ display: "flex", gap: "var(--s-2)" }}>
          {["As", "Kh", "Qd", "Jc"].map((c) => <CardChip key={c} card={c} size="lg" />)}
        </div>
      </Section>

      <Section title="Type scale" note="Tabular figures on every number that can change.">
        {[
          ["--t-44", "44 hero"], ["--t-28", "28"], ["--t-20", "20"],
          ["--t-16", "16"], ["--t-14", "14 body"], ["--t-12", "12"], ["--t-11", "11 label"],
        ].map(([v, l]) => (
          <div key={v} className="num" style={{ fontSize: `var(${v})`, lineHeight: 1.3 }}>
            {l} — 0123456789
          </div>
        ))}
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
