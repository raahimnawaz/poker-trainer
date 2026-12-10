import { DECKS, FACES, FONTS, useLook, type Font } from "../prefs";

/** Card face, card back and font: small switches under the header. */
export function LookBar() {
  const { face, setFace, deck, setDeck, font, setFont } = useLook();
  return (
    <div className="look-bar">
      <Toggle label="cards" options={FACES} value={face} onChange={setFace} />
      <Toggle label="backs" options={DECKS} value={deck} onChange={setDeck} />
      <label className="look-group">
        <span className="band-label">font</span>
        <select value={font} onChange={(e) => setFont(e.target.value as Font)}>
          {Object.entries(FONTS).map(([k, name]) => (
            <option key={k} value={k}>{name}</option>
          ))}
        </select>
      </label>
    </div>
  );
}

function Toggle<T extends string>({ label, options, value, onChange }: {
  label: string;
  options: readonly T[];
  value: T;
  onChange: (v: T) => void;
}) {
  return (
    <span className="look-group" role="group" aria-label={label}>
      <span className="band-label">{label}</span>
      <span className="seg">
        {options.map((o) => (
          <button key={o} className={o === value ? "on" : ""}
                  aria-pressed={o === value} onClick={() => onChange(o)}>
            {o}
          </button>
        ))}
      </span>
    </span>
  );
}
