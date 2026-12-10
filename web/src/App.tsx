import { useCallback, useEffect, useRef, useState } from "react";
import { analyze, type Analysis, type AnalyzeRequest } from "./api";
import { CardRow } from "./components/CardChip";
import { Band1Range } from "./components/Band1Range";
import { Band2Equity } from "./components/Band2Equity";
import { Band3Decision } from "./components/Band3Decision";
import { Band4Runouts } from "./components/Band4Runouts";
import { Styleguide } from "./Styleguide";
import { Table } from "./components/Table";
import { LookBar } from "./components/LookBar";

const PRESETS: { name: string; req: Partial<AnalyzeRequest> }[] = [
  { name: "ace-high vs strong", req: { hero: "As Kd", board: "Qh 7s 2c", range: "22+,ATs+,KQs,AQo+,KQo", pot: 150, to_call: 50 } },
  { name: "nut flush draw", req: { hero: "As Ks", board: "7s 2s 9h", range: "QQ+,AQs,AKo", pot: 100, to_call: 50 } },
  { name: "set vs overpair", req: { hero: "7h 7d", board: "Qh 7s 2c", range: "QQ+,AQs,AQo", pot: 200, to_call: 75 } },
  { name: "preflop", req: { hero: "As Kd", board: "", range: "22+,ATs+,AQo+", pot: 7, to_call: 5 } },
];

export default function App() {
  const [req, setReq] = useState<AnalyzeRequest>({
    hero: "As Kd",
    board: "Qh 7s 2c",
    range: "22+,ATs+,KQs,AQo+,KQo",
    pot: 150,
    to_call: 50,
    stack: 500,
  });
  const [data, setData] = useState<Analysis | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [showGuide, setShowGuide] = useState(
    () => new URLSearchParams(location.search).has("styleguide")
  );
  const [mode, setMode] = useState<"play" | "analyse">("play");
  const latest = useRef(0);

  const run = useCallback(async (r: AnalyzeRequest) => {
    const id = ++latest.current;
    setBusy(true);
    try {
      const res = await analyze(r);
      if (id === latest.current) {
        setData(res);
        setError(null);
      }
    } catch (e) {
      if (id === latest.current) setError((e as Error).message);
    } finally {
      if (id === latest.current) setBusy(false);
    }
  }, []);

  // Debounced: typing a board should not fire a request per keystroke. Gated
  // on the mode so playing a hand does not also drive the analyse endpoint.
  useEffect(() => {
    if (mode !== "analyse") return;
    const t = setTimeout(() => run(req), 250);
    return () => clearTimeout(t);
  }, [req, run, mode]);

  if (showGuide) return <Styleguide onBack={() => setShowGuide(false)} />;

  const set = (patch: Partial<AnalyzeRequest>) => setReq((r) => ({ ...r, ...patch }));

  return (
    <div style={{ maxWidth: 1180, margin: "0 auto", padding: "var(--s-6) var(--s-4) var(--s-12)" }}>
      <header className="app-header" style={{ display: "flex", alignItems: "baseline", gap: "var(--s-3)", marginBottom: "var(--s-4)", flexWrap: "wrap" }}>
        <h1 style={{
          margin: 0, fontSize: "var(--t-20)", fontWeight: 650, letterSpacing: "-0.01em",
        }}>
          Poker <span style={{ color: "var(--gold)" }}>Trainer</span>
        </h1>
        <span className="muted app-tagline" style={{ fontSize: "var(--t-12)" }}>
          not just what your equity is — why
        </span>
        <span style={{ marginLeft: "auto", display: "flex", gap: "var(--s-1)" }}>
          {(["play", "analyse"] as const).map((m) => (
            <button
              key={m}
              onClick={() => setMode(m)}
              style={{
                borderColor: mode === m ? "var(--gold)" : "var(--line)",
                color: mode === m ? "var(--gold-bright)" : "var(--text-secondary)",
              }}
            >
              {m}
            </button>
          ))}
          <button onClick={() => setShowGuide(true)}>styleguide</button>
        </span>
      </header>

      <LookBar />

      {mode === "play" && <Table />}

      {mode === "analyse" && <>
      <section className="panel" style={{ padding: "var(--s-3) var(--s-4)", marginBottom: "var(--s-3)" }}>
        <div style={{ display: "flex", gap: "var(--s-4)", flexWrap: "wrap", alignItems: "flex-end" }}>
          <Field label="your hand" width={110}>
            <input type="text" value={req.hero} onChange={(e) => set({ hero: e.target.value })} style={{ width: "100%" }} />
          </Field>
          <Field label="board" width={150}>
            <input type="text" value={req.board} placeholder="preflop"
                   onChange={(e) => set({ board: e.target.value })} style={{ width: "100%" }} />
          </Field>
          <Field label="their range" width={260}>
            <input type="text" value={req.range} onChange={(e) => set({ range: e.target.value })} style={{ width: "100%" }} />
          </Field>
          <Field label="pot" width={72}>
            <input type="number" value={req.pot} onChange={(e) => set({ pot: +e.target.value })} style={{ width: "100%" }} />
          </Field>
          <Field label="to call" width={72}>
            <input type="number" value={req.to_call} onChange={(e) => set({ to_call: +e.target.value })} style={{ width: "100%" }} />
          </Field>
          <Field label="stack" width={80}>
            <input type="number" value={req.stack} onChange={(e) => set({ stack: +e.target.value })} style={{ width: "100%" }} />
          </Field>
          <div style={{ display: "flex", gap: "var(--s-1)", flexWrap: "wrap" }}>
            {PRESETS.map((p) => (
              <button key={p.name} onClick={() => set(p.req)} style={{ fontSize: "var(--t-11)" }}>
                {p.name}
              </button>
            ))}
          </div>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: "var(--s-3)", marginTop: "var(--s-3)" }}>
          <CardRow cards={data?.hero ?? []} size="lg" />
          <span className="muted">vs</span>
          <CardRow cards={data?.board ?? []} size="lg" empty="preflop" />
          <span style={{ marginLeft: "auto", fontSize: "var(--t-11)" }} className="muted num">
            {busy && "computing… "}
            {data && Object.entries(data.timings_ms).map(([k, v]) => `${k} ${v}ms`).join("  ·  ")}
          </span>
        </div>
      </section>

      {error && (
        <div className="panel" style={{
          padding: "var(--s-3)", marginBottom: "var(--s-3)",
          borderColor: "var(--neg)", color: "var(--neg)",
        }}>
          {error}
        </div>
      )}

      {data && (
        <div style={{ display: "grid", gap: "var(--s-3)", opacity: busy ? 0.65 : 1, transition: "opacity 120ms var(--ease)" }}>
          <Band1Range data={data} />
          <Band2Equity data={data} />
          <Band3Decision data={data} />
          <Band4Runouts data={data} />
        </div>
      )}
      </>}
    </div>
  );
}

function Field({ label, width, children }: { label: string; width: number; children: React.ReactNode }) {
  return (
    <label style={{ width }}>
      <span className="band-label" style={{ display: "block", marginBottom: 3 }}>{label}</span>
      {children}
    </label>
  );
}
