import './HallPicker.css';

// What the advisor chooses between. `id` is what gets saved as room.hall_style.
export const HALL_STYLES = [
  { id: 'atelier', name: 'Atelier', blurb: 'Sculpted white walls, warm light from above, soft grey floor. Quiet and luminous.' },
  { id: 'noir', name: 'Noir', blurb: 'White walls on a black floor, a line of light along the edges. Dramatic and modern.' },
];

// Frames drawn in perspective on one wall of the little preview.
function frames(side) {
  const top = (x) => (x * 48) / 46;
  const height = (x) => 150 - (x * 106) / 46;
  const x = (v) => (side < 0 ? v : 120 - v);
  return [[5, 16], [21, 29], [33, 39]].map(([a, b], i) => {
    const q = (px, f) => [x(px), top(px) + f * height(px)];
    const pts = [q(a, 0.3), q(b, 0.3), q(b, 0.62), q(a, 0.62)].map((p) => p.join(',')).join(' ');
    return <polygon key={`${side}${i}`} points={pts} className="hp-frame" />;
  });
}

function Preview({ id }) {
  const noir = id === 'noir';
  return (
    <svg viewBox="0 0 120 150" role="img" aria-hidden="true" className="hp-svg" preserveAspectRatio="xMidYMid slice">
      <rect width="120" height="150" fill={noir ? '#0f0f11' : '#eeece8'} />
      <polygon points="0,0 120,0 74,48 46,48" fill={noir ? '#17171a' : '#fbfaf8'} />
      <polygon points="0,0 46,48 46,92 0,150" fill={noir ? '#f4f4f2' : '#f7f5f1'} />
      <polygon points="120,0 74,48 74,92 120,150" fill={noir ? '#e6e6e3' : '#efece6'} />
      <polygon points="0,150 46,92 74,92 120,150" fill={noir ? '#0b0b0c' : '#8f8b83'} />
      <rect x="46" y="48" width="28" height="44" fill={noir ? '#d9d9d6' : '#f1eee8'} />
      {frames(-1)}{frames(1)}
      {noir ? (
        <>
          <line x1="0" y1="146" x2="46" y2="91" className="hp-led" />
          <line x1="120" y1="146" x2="74" y2="91" className="hp-led" />
          <circle cx="60" cy="14" r="5" fill="#fff" /><circle cx="60" cy="33" r="3" fill="#fff" />
        </>
      ) : (
        <>
          <line x1="0" y1="18" x2="46" y2="53" className="hp-cove" />
          <line x1="120" y1="18" x2="74" y2="53" className="hp-cove" />
        </>
      )}
    </svg>
  );
}

/** Radio cards for the advisor's room form: <HallPicker value={hall} onChange={setHall} /> */
export default function HallPicker({ value = 'atelier', onChange, disabled = false, name = 'hall_style' }) {
  return (
    <fieldset className="hall-picker" disabled={disabled}>
      <legend>Gallery for this viewing</legend>
      <p className="hp-hint">The hall your client walks through. Pick the one that suits the collector and the work.</p>
      <div className="hp-grid">
        {HALL_STYLES.map((h) => (
          <label key={h.id} className={`hp-card${value === h.id ? ' on' : ''}`}>
            <input type="radio" name={name} value={h.id} checked={value === h.id} onChange={() => onChange?.(h.id)} />
            <Preview id={h.id} />
            <span className="hp-name">{h.name}</span>
            <span className="hp-blurb">{h.blurb}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}