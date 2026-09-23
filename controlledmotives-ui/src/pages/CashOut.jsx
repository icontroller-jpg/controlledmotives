import { useState, useRef, useEffect } from 'react';
import { api } from '../api';
import './UploadPage.css';
import CreationDisclosure from '../components/CreationDisclosure';
import ProcessingStatusBadge from '../components/ProcessingStatusBadge';

/* ── Icons ────────────────────────────────────────────────────── */
const IconImage = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round">
    <rect x="3" y="3" width="18" height="18" rx="2" />
    <circle cx="8.5" cy="8.5" r="1.5" />
    <polyline points="21 15 16 10 5 21" />
  </svg>
);

const IconX = ({ size = 8 }) => (
  <svg width={size} height={size} viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
    <line x1="1" y1="1" x2="9" y2="9" />
    <line x1="9" y1="1" x2="1" y2="9" />
  </svg>
);

const IconChevron = () => (
  <svg width="10" height="6" viewBox="0 0 10 6" fill="none">
    <path d="M1 1l4 4 4-4" stroke="#ccc" strokeWidth="1.2" strokeLinecap="round" />
  </svg>
);

const IconLock = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
    <rect x="3" y="11" width="18" height="11" rx="2" />
    <path d="M7 11V7a5 5 0 0 1 10 0v4" />
  </svg>
);

const IconCalendar = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
    <rect x="3" y="4" width="18" height="18" rx="2" />
    <line x1="3" y1="9" x2="21" y2="9" />
    <line x1="8" y1="2" x2="8" y2="6" />
    <line x1="16" y1="2" x2="16" y2="6" />
  </svg>
);

const IconChevronBack = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <polyline points="15 18 9 12 15 6" />
  </svg>
);

/* ── Chain Icons ───────────────────────────────────────────────── */
const EthIcon = () => (
  <svg width="12" height="12" viewBox="0 0 24 24" fill="none">
    <path d="M12 2L4 12.5l8 4.5 8-4.5L12 2z" fill="#5851d8" />
    <path d="M4 12.5L12 22l8-9.5-8 4.5-8-4.5z" fill="#7c73e6" />
  </svg>
);

const PolyIcon = () => (
  <svg width="12" height="12" viewBox="0 0 24 24" fill="none">
    <polygon points="12,2 22,7 22,17 12,22 2,17 2,7" fill="#8247e5" />
  </svg>
);

const SolIcon = () => (
  <svg width="12" height="12" viewBox="0 0 24 24" fill="none">
    <rect x="3" y="4" width="18" height="3" rx="1" fill="#14f195" />
    <rect x="3" y="10.5" width="18" height="3" rx="1" fill="#9945ff" />
    <rect x="3" y="17" width="18" height="3" rx="1" fill="#14f195" />
  </svg>
);

const OtherIcon = () => (
  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#bbb" strokeWidth="1.5">
    <circle cx="12" cy="12" r="9" />
    <path d="M12 8v4l3 3" />
  </svg>
);

const FeedImagePlaceholder = () => (
  <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="#ccc" strokeWidth="1">
    <rect x="3" y="3" width="18" height="18" rx="2" />
    <circle cx="8.5" cy="8.5" r="1.5" />
    <polyline points="21 15 16 10 5 21" />
  </svg>
);

/* ── Constants ─────────────────────────────────────────────────── */
const CHAINS = [
  { name: 'Ethereum', icon: <EthIcon />, bg: '#ecebff' },
  { name: 'Polygon',  icon: <PolyIcon />, bg: '#f0ebff' },
  { name: 'Solana',   icon: <SolIcon />,  bg: '#e8f5f0' },
  { name: 'Other',    icon: <OtherIcon />, bg: '#f5f5f5' },
];

const AI_CAPTIONS = [
  'A meditation on form and intent.',
  'Where concept meets craft.',
  'Silence rendered visible.',
  'An inquiry into light and absence.',
  'The art of deliberate restraint.',
];

const EXHIBITION_TYPES = [
  { value: 'solo',        label: 'Solo exhibition' },
  { value: 'group',       label: 'Group exhibition' },
  { value: 'curated',     label: 'Curated show' },
  { value: 'art_fair',    label: 'Art fair' },
  { value: 'pop_up',      label: 'Pop-up' },
  { value: 'virtual',     label: 'Virtual / online' },
  { value: 'permanent',   label: 'Permanent collection' },
  { value: 'auction',     label: 'Auction / sale' },
];

const MAX_ITEMS = 10;

/* ── Wizard steps ─────────────────────────────────────────────────
   Same slot count for both roles so the step bar lines up; the
   content behind each slot differs for artist vs gallery. */
const ARTIST_STEPS  = ['Image', 'Details', 'Pricing', 'Blockchain', 'Review'];
const GALLERY_STEPS = ['Image', 'Details', 'Exhibition', 'Availability', 'Review'];

/* ── Draft item factory ──────────────────────────────────────────
   One "item" = one piece = one Post once submitted. The whole page
   now edits an array of these; batch submit loops over the array. */
function makeEmptyItem() {
  return {
    _key: `item-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    imgFile: null,
    imgUrl: '',
    imgLoaded: false,
    title: '',
    description: '',
    caption: '',
    artType: '',
    price: '',
    tags: [],
    chain: 'Ethereum',
    isNFT: false,
    isSale: true,
    // Editions
    isLimitedEdition: false,
    editionTotal: '',

    // Artist creation disclosure — artists only (galleries submit
    // exhibitions, not individual artworks, so this doesn't apply).
    creationDisclosure: {
      creation_method: '',
      ai_involvement: '',
      ai_tools_declared: '',
    },

    // Gallery / exhibition
    exhibitionForm: {
      exhibition_title: '',
      exhibition_type: '',
      curator: '',
      venue: '',
      city: '',
      exhibition_start: '',
      exhibition_end: '',
      press_note: '',
      admission: '',
      artist_count: '',
    },
    exhibitionErrors: {},
  };
}

/* ── Tag Input ────────────────────────────────────────────────── */
function TagInput({ tags, onChange }) {
  const [input, setInput] = useState('');
  const add = (val) => {
    const clean = val.trim().toLowerCase().replace(/\s+/g, '-');
    if (clean && !tags.includes(clean) && tags.length < 12) onChange([...tags, clean]);
    setInput('');
  };
  const handleKey = (e) => {
    if (['Enter', ',', ' '].includes(e.key)) { e.preventDefault(); add(input); }
    if (e.key === 'Backspace' && !input && tags.length) onChange(tags.slice(0, -1));
  };
  return (
    <div className="up-tag-field">
      {tags.map(t => (
        <span key={t} className="up-tag">
          {t}
          <button type="button" onClick={() => onChange(tags.filter(x => x !== t))}><IconX /></button>
        </span>
      ))}
      <input
        className="up-tag-input"
        value={input}
        onChange={e => setInput(e.target.value)}
        onKeyDown={handleKey}
        onBlur={() => input && add(input)}
        placeholder={tags.length === 0 ? 'Add tags — Enter or comma' : ''}
        disabled={tags.length >= 12}
      />
    </div>
  );
}

/* ── Toggle Row ───────────────────────────────────────────────── */
function ToggleRow({ label, sub, value, onChange, disabled }) {
  return (
    <div className={`up-toggle-row ${disabled ? 'is-disabled' : ''}`}
      onClick={() => !disabled && onChange(!value)}>
      <div>
        <div className="up-toggle-label">{label}</div>
        <div className="up-toggle-sub">{sub}</div>
      </div>
      <div className={`up-toggle ${value ? 'is-on' : ''} ${disabled ? 'is-disabled' : ''}`} />
    </div>
  );
}

/* ── Plan Gate Banner ─────────────────────────────────────────── */
function PlanGateBanner({ plan, onUpgrade }) {
  if (!plan || plan.can_post) return null;

  const messages = {
    free_limit:         `You've used all ${plan.posts_limit} free posts this month.`,
    free_renewal_limit: 'Free plan: 1 post per month after your first month.',
    monthly_limit:      `You've used ${plan.posts_used}/${plan.posts_limit} posts this month.`,
  };

  return (
    <div className="up-plan-gate">
      <div className="up-plan-gate-icon"><IconLock /></div>
      <div className="up-plan-gate-body">
        <p className="up-plan-gate-title">Post limit reached</p>
        <p className="up-plan-gate-msg">{messages[plan.reason] || 'Upgrade to keep posting.'}</p>
      </div>
      <button className="up-plan-gate-btn" onClick={onUpgrade}>Upgrade</button>
    </div>
  );
}

/* ── Step bar ─────────────────────────────────────────────────────
   Mirrors the CashOut.jsx wizard pattern: numbered nodes, a filled
   line between completed steps, generalized to take a `steps` list. */
function StepBar({ steps, current }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', margin: '20px 0 28px' }}>
      {steps.map((label, i) => {
        const done   = i < current;
        const active = i === current;
        return (
          <div key={label} style={{ display: 'flex', alignItems: 'center', flex: i < steps.length - 1 ? 1 : 'none' }}>
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 4, flexShrink: 0 }}>
              <div style={{
                width: 26, height: 26, borderRadius: '50%',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                fontSize: 11, fontWeight: 600,
                background: done ? '#111' : active ? '#111' : 'var(--off-white, #fafafa)',
                color: done || active ? '#fff' : 'var(--text-muted, #8e8e8e)',
                border: !done && !active ? '1px solid var(--light-grey, #dbdbdb)' : 'none',
                transition: 'all .2s',
              }}>
                {done ? '✓' : i + 1}
              </div>
              <span style={{
                fontSize: 9, fontWeight: 600, letterSpacing: '.06em',
                textTransform: 'uppercase', whiteSpace: 'nowrap',
                color: active ? 'var(--text-dark, #111)' : 'var(--text-muted, #8e8e8e)',
              }}>{label}</span>
            </div>
            {i < steps.length - 1 && (
              <div style={{
                flex: 1, height: 1, margin: '0 4px 16px',
                background: done ? '#111' : 'var(--light-grey, #dbdbdb)',
                transition: 'background .3s',
              }} />
            )}
          </div>
        );
      })}
    </div>
  );
}

/* ── Exhibition Fields (gallery only) ────────────────────────── */
function ExhibitionFields({ form, onChange, errors }) {
  const set = (key, val) => onChange({ ...form, [key]: val });

  return (
    <>
      <p className="up-section-title">Exhibition details</p>

      <div className="up-seg">
        <p className="up-lbl">Exhibition title <span className="up-req">*</span></p>
        <input
          className="up-inp"
          type="text"
          value={form.exhibition_title}
          onChange={e => set('exhibition_title', e.target.value)}
          placeholder="e.g. Echoes of Form — A Survey"
          maxLength={255}
        />
        {errors.exhibition_title && <p className="up-field-error">{errors.exhibition_title}</p>}
      </div>

      <div className="up-row2 up-seg">
        <div>
          <p className="up-lbl">Exhibition type</p>
          <div className="up-select-wrap">
            <select
              className="up-sel"
              value={form.exhibition_type}
              onChange={e => set('exhibition_type', e.target.value)}
            >
              <option value="">Select type</option>
              {EXHIBITION_TYPES.map(t => (
                <option key={t.value} value={t.value}>{t.label}</option>
              ))}
            </select>
            <span className="up-sel-arrow"><IconChevron /></span>
          </div>
        </div>
        <div>
          <p className="up-lbl">Curator / organiser</p>
          <input
            className="up-inp"
            type="text"
            value={form.curator}
            onChange={e => set('curator', e.target.value)}
            placeholder="Curator name"
            maxLength={120}
          />
        </div>
      </div>

      <div className="up-row2 up-seg">
        <div>
          <p className="up-lbl">Venue</p>
          <input
            className="up-inp"
            type="text"
            value={form.venue}
            onChange={e => set('venue', e.target.value)}
            placeholder="e.g. Tate Modern, London"
            maxLength={180}
          />
        </div>
        <div>
          <p className="up-lbl">City</p>
          <input
            className="up-inp"
            type="text"
            value={form.city}
            onChange={e => set('city', e.target.value)}
            placeholder="e.g. Mumbai"
            maxLength={80}
          />
        </div>
      </div>

      <div className="up-row2 up-seg">
        <div>
          <p className="up-lbl">
            <span className="up-lbl-icon"><IconCalendar /></span>
            Opens
          </p>
          <input
            className="up-inp"
            type="date"
            value={form.exhibition_start}
            onChange={e => set('exhibition_start', e.target.value)}
          />
        </div>
        <div>
          <p className="up-lbl">
            <span className="up-lbl-icon"><IconCalendar /></span>
            Closes
          </p>
          <input
            className="up-inp"
            type="date"
            value={form.exhibition_end}
            onChange={e => set('exhibition_end', e.target.value)}
          />
          {errors.exhibition_end && <p className="up-field-error">{errors.exhibition_end}</p>}
        </div>
      </div>

      <div className="up-seg">
        <p className="up-lbl">Press note / catalogue text</p>
        <div className="up-field-wrap">
          <textarea
            className="up-inp up-textarea"
            value={form.press_note}
            onChange={e => set('press_note', e.target.value)}
            placeholder="Context for press, collectors, or the catalogue…"
            maxLength={600}
            rows={3}
          />
          <span className="up-char-count">{form.press_note.length}/600</span>
        </div>
      </div>

      <div className="up-row2 up-seg">
        <div>
          <p className="up-lbl">Admission</p>
          <div className="up-select-wrap">
            <select
              className="up-sel"
              value={form.admission}
              onChange={e => set('admission', e.target.value)}
            >
              <option value="">— select —</option>
              <option value="free">Free</option>
              <option value="ticketed">Ticketed</option>
              <option value="invitation">By invitation</option>
              <option value="members">Members only</option>
            </select>
            <span className="up-sel-arrow"><IconChevron /></span>
          </div>
        </div>
        <div>
          <p className="up-lbl">Number of artists</p>
          <input
            className="up-inp"
            type="number"
            min="1"
            step="1"
            value={form.artist_count}
            onChange={e => set('artist_count', e.target.value)}
            placeholder="e.g. 12"
          />
        </div>
      </div>
    </>
  );
}

/* ── Draft rail — switch between / add / remove pieces ─────────── */
function DraftRail({ items, activeIdx, onSelect, onAdd, onRemove }) {
  return (
    <div className="up-draft-rail">
      {items.map((it, i) => (
        <div
          key={it._key}
          className={`up-draft-thumb ${i === activeIdx ? 'is-active' : ''}`}
          onClick={() => onSelect(i)}
        >
          {it.imgUrl
            ? <img src={it.imgUrl} alt="" />
            : <div className="up-draft-thumb-empty"><IconImage /></div>}
          <span className="up-draft-thumb-num">{i + 1}</span>
          {items.length > 1 && (
            <button
              type="button"
              className="up-draft-thumb-remove"
              onClick={(e) => { e.stopPropagation(); onRemove(i); }}
              aria-label={`Remove piece ${i + 1}`}
            >
              <IconX size={8} />
            </button>
          )}
        </div>
      ))}
      {items.length < MAX_ITEMS && (
        <button type="button" className="up-draft-thumb up-draft-thumb-add" onClick={onAdd}>
          <span>+</span>
        </button>
      )}
    </div>
  );
}

/* ── Options menu — change price / edit settings / delete a published post ── */
function ArtworkOptionsMenu({ res, isGallery, onDeleted, onUpdated }) {
  const [open, setOpen]     = useState(false);
  const [mode, setMode]     = useState(null); // null | 'price' | 'settings'
  const [saving, setSaving] = useState(false);
  const [menuError, setMenuError] = useState('');
  const [priceDraft, setPriceDraft] = useState(res.price ?? '');
  const [settingsDraft, setSettingsDraft] = useState({
    title: res.title || '',
    price: res.price ?? '',
    is_for_sale: !!res.is_for_sale,
    edition_total: res.edition_total ?? '',
  });
  const menuRef = useRef();

  useEffect(() => {
    const onDocClick = (e) => {
      if (menuRef.current && !menuRef.current.contains(e.target)) {
        setOpen(false);
        setMode(null);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, []);

  const savePrice = async () => {
    if (!priceDraft || isNaN(parseFloat(priceDraft))) {
      setMenuError('Enter a valid price.');
      return;
    }
    setSaving(true); setMenuError('');
    try {
      const updated = await api.updatePost(res.id, { price: priceDraft });
      onUpdated(res.id, updated);
      setMode(null); setOpen(false);
    } catch (err) {
      setMenuError(err.message || 'Could not update price.');
    } finally {
      setSaving(false);
    }
  };

  const saveSettings = async () => {
    if (!settingsDraft.title.trim()) { setMenuError('Title is required.'); return; }
    if (!settingsDraft.price || isNaN(parseFloat(settingsDraft.price))) {
      setMenuError('Enter a valid price.'); return;
    }
    setSaving(true); setMenuError('');
    try {
      const payload = {
        title: settingsDraft.title.trim(),
        price: settingsDraft.price,
        is_for_sale: settingsDraft.is_for_sale,
      };
      if (!isGallery) {
        payload.edition_total = settingsDraft.edition_total || null;
      }
      const updated = await api.updatePost(res.id, payload);
      onUpdated(res.id, updated);
      setMode(null); setOpen(false);
    } catch (err) {
      setMenuError(err.message || 'Could not save changes.');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!window.confirm("Delete this post? This can't be undone.")) return;
    setSaving(true); setMenuError('');
    try {
      await api.deletePost(res.id);
      onDeleted(res.id);
    } catch (err) {
      setMenuError(err.message || 'Could not delete post.');
      setSaving(false);
    }
  };

  return (
    <div className="up-opts" ref={menuRef}>
      <button
        type="button"
        className="up-opts-trigger"
        onClick={() => setOpen(o => !o)}
        aria-label="Artwork options"
      >
        ⋯
      </button>
      {open && (
        <div className="up-opts-menu">
          {mode === null && (
            <>
              <button type="button" onClick={() => setMode('price')}>Change price</button>
              <button type="button" onClick={() => setMode('settings')}>Edit artwork settings</button>
              <button
                type="button"
                className="up-opts-danger"
                onClick={handleDelete}
                disabled={saving}
              >
                {saving ? 'Deleting…' : 'Delete post'}
              </button>
            </>
          )}

          {mode === 'price' && (
            <div className="up-opts-form">
              <p className="up-opts-form-title">New price (USD)</p>
              <div className="up-price-wrap">
                <span className="up-price-pre">$</span>
                <input
                  className="up-inp up-price-inp" type="number" min="0" step="0.01"
                  value={priceDraft} onChange={e => setPriceDraft(e.target.value)}
                />
              </div>
              {menuError && <p className="up-field-error">{menuError}</p>}
              <div className="up-opts-form-actions">
                <button type="button" onClick={() => { setMode(null); setMenuError(''); }}>Cancel</button>
                <button type="button" className="up-opts-save" onClick={savePrice} disabled={saving}>
                  {saving ? 'Saving…' : 'Save'}
                </button>
              </div>
            </div>
          )}

          {mode === 'settings' && (
            <div className="up-opts-form">
              <p className="up-opts-form-title">Artwork settings</p>

              <label className="up-opts-label">Title</label>
              <input
                className="up-inp"
                value={settingsDraft.title}
                onChange={e => setSettingsDraft(d => ({ ...d, title: e.target.value }))}
              />

              <label className="up-opts-label">Price (USD)</label>
              <div className="up-price-wrap">
                <span className="up-price-pre">$</span>
                <input
                  className="up-inp up-price-inp" type="number" min="0" step="0.01"
                  value={settingsDraft.price}
                  onChange={e => setSettingsDraft(d => ({ ...d, price: e.target.value }))}
                />
              </div>

              {!isGallery && (
                <>
                  <label className="up-opts-label">Edition size</label>
                  <input
                    className="up-inp" type="number" min="1" step="1"
                    value={settingsDraft.edition_total}
                    onChange={e => setSettingsDraft(d => ({ ...d, edition_total: e.target.value }))}
                    placeholder="Leave blank for open edition"
                  />
                </>
              )}

              <ToggleRow
                label="List for sale"
                sub="Visible to collectors as available to buy"
                value={settingsDraft.is_for_sale}
                onChange={(v) => setSettingsDraft(d => ({ ...d, is_for_sale: v }))}
              />

              {menuError && <p className="up-field-error">{menuError}</p>}
              <div className="up-opts-form-actions">
                <button type="button" onClick={() => { setMode(null); setMenuError(''); }}>Cancel</button>
                <button type="button" className="up-opts-save" onClick={saveSettings} disabled={saving}>
                  {saving ? 'Saving…' : 'Save changes'}
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/* ── Result card — full mint/exhibition detail per published piece ── */
function formatDate(d) {
  return d ? new Date(d).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) : '—';
}

function ResultCard({ r, index, isGallery, onDeleted, onUpdated }) {
  const title = r.title || `Piece ${index + 1}`;

  if (!r.ok) {
    return (
      <div className="up-result-card up-result-card--error">
        <p className="up-result-title">{title}</p>
        <p className="up-result-error">⚠️ {r.error}</p>
      </div>
    );
  }

  const res = r.result || {};

  // token_id is null-by-design until a lazy-minted piece actually sells —
  // a bare "—" there reads like something failed, so say why instead.
  const tokenIdValue = res.token_id
    ? res.token_id
    : res.mint_status === 'voucher_ready'
      ? 'Assigned when sold'
      : res.mint_status === 'pending'
        ? 'Pending'
        : res.mint_status === 'failed'
          ? '—'
          : '—';

  const rows = isGallery
    ? [
        { label: 'Exhibition', value: res.exhibition_title || title },
        { label: 'Venue',      value: res.venue || '—' },
        { label: 'Opens',      value: formatDate(res.exhibition_start) },
        { label: 'Closes',     value: formatDate(res.exhibition_end) },
      ]
    : [
        { label: 'Contract',  value: res.blockchain_address || '—' },
        { label: 'Token ID',  value: tokenIdValue },
        { label: 'Status',    value: res.mint_status || '—' },
        {
          label: 'Edition',
          value: res.edition_total
            ? `${res.remaining_count ?? res.edition_total} of ${res.edition_total} left`
            : 'Open edition',
        },
        {
          label: 'IPFS',
          value: res.token_uri
            ? <a href={res.token_uri} target="_blank" rel="noreferrer">View metadata ↗</a>
            : '—',
        },
      ];

  return (
    <div className="up-result-card">
      <div className="up-result-header">
        <p className="up-result-title">{title}</p>
        <ArtworkOptionsMenu
          res={res}
          isGallery={isGallery}
          onDeleted={onDeleted}
          onUpdated={onUpdated}
        />
      </div>

      {/* Enhancement pipeline status — only renders once this Post has
          been promoted to an Artwork (is_listed) and the response
          carries an artwork_id. Unverified: whether PostSerializer
          actually returns artwork_id on createPost's response. */}
      {res.artwork_id && (
        <ProcessingStatusBadge artworkId={res.artwork_id} api={api} />
      )}

      <div className="up-success-meta">
        {rows.map(({ label, value }) => (
          <div key={label} className="up-success-row">
            <span className="up-success-label">{label}</span>
            <span className="up-success-val">{value ?? '—'}</span>
          </div>
        ))}
      </div>
      {res.mint_error && (
        <p className="up-mint-error">⚠️ Voucher note: {res.mint_error}</p>
      )}
    </div>
  );
}

/* ── Main Page ────────────────────────────────────────────────── */
export default function UploadPage() {
  const [items, setItems]       = useState([makeEmptyItem()]);
  const [activeIdx, setActiveIdx] = useState(0);

  // ── Wizard step, page-level (persists across items in the batch;
  // switching the active piece resets it back to the start) ─────
  const [step, setStep] = useState(0);

  const [submitting, setSubmitting]     = useState(false);
  const [submitProgress, setSubmitProgress] = useState({ done: 0, total: 0 });
  const [results, setResults]           = useState([]);
  const [submitted, setSubmitted]       = useState(false);
  const [error, setError]               = useState('');
  const [dragging, setDragging]         = useState(false);

  // ── User type detection ───────────────────────────────────────
  const [userType, setUserType]         = useState('artist'); // 'artist' | 'gallery'
  const [userTypeLoading, setUserTypeLoading] = useState(true);

  // ── Wallet from API, not MetaMask ────────────────────────────
  const [walletAddress, setWalletAddress] = useState('');
  const [walletLoading, setWalletLoading] = useState(true);

  // ── Plan info ─────────────────────────────────────────────────
  const [plan, setPlan]               = useState(null);
  const [planLoading, setPlanLoading] = useState(true);

  const fileRef         = useRef();
  const captionTimerRef = useRef();

  const isGallery = userType === 'gallery';
  const item = items[activeIdx];
  const STEPS = isGallery ? GALLERY_STEPS : ARTIST_STEPS;

  const updateItem = (idx, patch) => {
    setItems(prev => prev.map((it, i) => (i === idx ? { ...it, ...patch } : it)));
  };

  const addItem = () => {
    setItems(prev => {
      if (prev.length >= MAX_ITEMS) return prev;
      const next = [...prev, makeEmptyItem()];
      setActiveIdx(next.length - 1);
      return next;
    });
    setStep(0);
  };

  const removeItem = (idx) => {
    setItems(prev => {
      if (prev.length <= 1) return prev;
      const next = prev.filter((_, i) => i !== idx);
      setActiveIdx(cur => {
        if (idx < cur) return cur - 1;
        if (idx === cur) return Math.max(0, idx - 1);
        return Math.min(cur, next.length - 1);
      });
      return next;
    });
    setStep(0);
  };

  const selectItem = (idx) => {
    setActiveIdx(idx);
    setStep(0);
  };

  // ── Load profile: wallet address + user type ─────────────────
  useEffect(() => {
    api.getMyProfile()
      .then(res => {
        const u = res.user ?? res;
        setWalletAddress(u.wallet_address || '');
        setUserType(u.user_type || 'artist');
      })
      .catch(() => {
        setWalletAddress('');
        setUserType('artist');
      })
      .finally(() => {
        setWalletLoading(false);
        setUserTypeLoading(false);
      });
  }, []);

  // ── Load plan info on mount ───────────────────────────────────
  useEffect(() => {
    api.getMyPlan()
      .then(data => setPlan(data.plan))
      .catch(() => setPlan(null))
      .finally(() => setPlanLoading(false));
  }, []);

  // ── AI caption — regenerates for whichever item is active ─────
  useEffect(() => {
    if (item.description.length > 20) {
      updateItem(activeIdx, { caption: 'Generating…' });
      clearTimeout(captionTimerRef.current);
      captionTimerRef.current = setTimeout(() => {
        updateItem(activeIdx, {
          caption: AI_CAPTIONS[Math.floor(Math.random() * AI_CAPTIONS.length)],
        });
      }, 900);
    } else if (item.caption) {
      updateItem(activeIdx, { caption: '' });
    }
    return () => clearTimeout(captionTimerRef.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [item.description, activeIdx]);

  const handleFile = async (file) => {
    if (!file || !file.type.startsWith('image/')) return;
    const url = await new Promise(res => {
      const r = new FileReader();
      r.onload = e => res(e.target.result);
      r.readAsDataURL(file);
    });
    updateItem(activeIdx, { imgFile: file, imgUrl: url, imgLoaded: true });
  };

  const onDrop = (e) => {
    e.preventDefault();
    setDragging(false);
    handleFile(e.dataTransfer.files[0]);
  };

  // ── Validate exhibition fields for an arbitrary item ──────────
  const validateExhibitionFor = (it) => {
    const e = {};
    if (!it.exhibitionForm.exhibition_title.trim()) {
      e.exhibition_title = 'Exhibition title is required.';
    }
    if (
      it.exhibitionForm.exhibition_start &&
      it.exhibitionForm.exhibition_end &&
      it.exhibitionForm.exhibition_end < it.exhibitionForm.exhibition_start
    ) {
      e.exhibition_end = 'Closing date must be after opening date.';
    }
    return e;
  };

  // ── Per-step validation for the currently active item — lets
  // "Continue" catch problems early instead of surfacing everything
  // only at the very end. The full batch is still re-checked on
  // final submit, since other pieces in the batch may not have been
  // stepped through yet. ─────────────────────────────────────────
  const stepFieldMap = isGallery
    ? { title: 0, image: 0, creation: 1, editions: 2, price: 2, exhibition: 2, availability: 3 }
    : { title: 0, image: 0, creation: 1, editions: 2, price: 2, artType: 2, blockchain: 3 };

  const validateStep = (idx) => {
    const it = items[activeIdx];
    if (idx === 0) {
      if (!it.title.trim()) { setError('Please give this piece a title.'); return false; }
      if (!it.imgFile)      { setError('Please add an image.'); return false; }
      return true;
    }
    if (idx === 1) {
      if (!isGallery && !it.creationDisclosure.creation_method) {
        setError('Please tell us how this artwork was created.');
        return false;
      }
      return true;
    }
    if (idx === 2) {
      if (!it.price) { setError('Please set a price.'); return false; }
      if (!isGallery && !it.artType) { setError('Please select an art type.'); return false; }
      if (it.isLimitedEdition && (!it.editionTotal || Number(it.editionTotal) < 1)) {
        setError('Enter a valid edition size.');
        return false;
      }
      if (isGallery) {
        const exErrors = validateExhibitionFor(it);
        if (Object.keys(exErrors).length) {
          updateItem(activeIdx, { exhibitionErrors: exErrors });
          setError('Please fix the exhibition details.');
          return false;
        }
      }
      return true;
    }
    return true;
  };

  const goNext = () => {
    if (!validateStep(step)) return;
    setError('');
    setStep(s => Math.min(s + 1, STEPS.length - 1));
  };

  const goBack = () => {
    setError('');
    setStep(s => Math.max(s - 1, 0));
  };

  const buildFormData = (it) => {
    const formData = new FormData();
    formData.append('title', it.title);
    formData.append('description', it.description);
    formData.append('images', it.imgFile);
    formData.append('price', it.price);
    formData.append('art_type', it.artType || 'fine_arts');
    formData.append('blockchain', it.chain.toLowerCase());
    formData.append('is_nft', it.isNFT ? 'true' : 'false');
    formData.append('is_for_sale', it.isSale ? 'true' : 'false');

    if (it.isLimitedEdition && it.editionTotal) {
      formData.append('edition_total', it.editionTotal);
    }

    if (it.isNFT && walletAddress) {
      formData.append('blockchain_address', walletAddress);
    }

    // Artist creation disclosure — lands on the Post row at upload time;
    // gets copied onto the Artwork's provenance once the piece is
    // listed/promoted (per backend_patches/views.patch.md, not yet seen).
    if (!isGallery && it.creationDisclosure.creation_method) {
      formData.append('creation_method', it.creationDisclosure.creation_method);
      if (it.creationDisclosure.ai_involvement) {
        formData.append('ai_involvement', it.creationDisclosure.ai_involvement);
      }
      if (it.creationDisclosure.ai_tools_declared) {
        formData.append('ai_tools_declared', it.creationDisclosure.ai_tools_declared);
      }
    }

    if (isGallery) {
      const ef = it.exhibitionForm;
      if (ef.exhibition_title) formData.append('exhibition_title', ef.exhibition_title.trim());
      if (ef.exhibition_type)  formData.append('exhibition_type',  ef.exhibition_type);
      if (ef.curator)          formData.append('curator',          ef.curator.trim());
      if (ef.venue)            formData.append('venue',            ef.venue.trim());
      if (ef.city)             formData.append('city',             ef.city.trim());
      if (ef.exhibition_start) formData.append('exhibition_start', ef.exhibition_start);
      if (ef.exhibition_end)   formData.append('exhibition_end',   ef.exhibition_end);
      if (ef.press_note)       formData.append('press_note',       ef.press_note.trim());
      if (ef.admission)        formData.append('admission',        ef.admission);
      if (ef.artist_count)     formData.append('artist_count',     ef.artist_count);
    }

    return formData;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();

    // Enter-key presses (or a stray submit) on a non-final step just
    // advance the wizard instead of firing the batch submit early.
    if (step < STEPS.length - 1) { goNext(); return; }

    if (plan && !plan.can_post) {
      window.location.href = '/pricing';
      return;
    }

    // Validate every draft before sending any of them.
    for (let i = 0; i < items.length; i++) {
      const it = items[i];
      if (!it.title.trim()) { setActiveIdx(i); setStep(stepFieldMap.title); setError(`Piece ${i + 1}: a title is required.`); return; }
      if (!it.imgFile)      { setActiveIdx(i); setStep(stepFieldMap.image); setError(`Piece ${i + 1}: an image is required.`); return; }
      if (!it.price)        { setActiveIdx(i); setStep(stepFieldMap.price); setError(`Piece ${i + 1}: please set a price.`); return; }
      if (!it.artType && !isGallery) {
        setActiveIdx(i); setStep(stepFieldMap.artType); setError(`Piece ${i + 1}: please select an art type.`); return;
      }
      if (!isGallery && !it.creationDisclosure.creation_method) {
        setActiveIdx(i);
        setStep(stepFieldMap.creation);
        setError(`Piece ${i + 1}: please tell us how this artwork was created.`);
        return;
      }
      if (it.isLimitedEdition && (!it.editionTotal || Number(it.editionTotal) < 1)) {
        setActiveIdx(i); setStep(stepFieldMap.editions); setError(`Piece ${i + 1}: enter a valid edition size.`); return;
      }
      if (isGallery) {
        const exErrors = validateExhibitionFor(it);
        if (Object.keys(exErrors).length) {
          setActiveIdx(i);
          setStep(stepFieldMap.exhibition);
          updateItem(i, { exhibitionErrors: exErrors });
          setError(`Piece ${i + 1}: please fix the exhibition details.`);
          return;
        }
      }
    }

    setError('');
    setSubmitting(true);
    setSubmitProgress({ done: 0, total: items.length });

    const outcomes = [];
    for (let i = 0; i < items.length; i++) {
      const it = items[i];
      try {
        const result = await api.createPost(buildFormData(it));
        outcomes.push({ ok: true, title: it.title, result });
      } catch (err) {
        const status = err.status ?? err.response?.status;
        const rawMessage = err.message || '';
        const isLimitError = status === 403 || rawMessage.includes('403');

        // Post-limit failures send the user straight to /pricing instead of
        // rendering a partial results screen — no point showing "N of M
        // published" when the real blocker is the plan, not the piece.
        if (isLimitError) {
          window.location.href = '/pricing';
          return;
        }

        outcomes.push({ ok: false, title: it.title, error: rawMessage || 'Something went wrong.' });
      }
      setSubmitProgress(p => ({ ...p, done: p.done + 1 }));
    }

    setResults(outcomes);
    setSubmitting(false);
    setSubmitted(true);
    api.getMyPlan().then(d => setPlan(d.plan)).catch(() => {});
  };

  const reset = () => {
    setItems([makeEmptyItem()]);
    setActiveIdx(0);
    setStep(0);
    setResults([]);
    setSubmitted(false);
    setError('');
    api.getMyPlan().then(d => setPlan(d.plan)).catch(() => {});
  };

  /* Art type label */
  const artTypeLabel = {
    fine_arts: 'Fine Arts', painting: 'Painting',
    drawing_illustration: 'Drawing & Illustration',
    sculpture: 'Sculpture', printmaking: 'Printmaking',
    ceramics_pottery: 'Ceramics & Pottery', digital_art: 'Digital Art',
    graphic_design: 'Graphic Design', '3d_art_rendering': '3D Art & Rendering',
    animation_motion_graphics: 'Animation & Motion',
    nft_crypto_art: 'NFT & Crypto Art', generative_ai_art: 'Generative AI Art',
    photography_cinematics: 'Photography & Cinematics',
    film_video: 'Film & Video', visual_effects_vfx: 'Visual Effects (VFX)',
    abstract_art: 'Abstract Art', conceptual_mixed_media: 'Conceptual & Mixed Media',
    installation_art: 'Installation Art', performance_art: 'Performance Art',
    street_art_graffiti: 'Street Art & Graffiti', tattoo_art: 'Tattoo Art',
    folk_traditional_art: 'Folk & Traditional Art',
  }[item.artType] || '— select art type —';

  const parsedPrice  = parseFloat(item.price);
  const priceDisplay = isNaN(parsedPrice) ? '$—' : '$' + parsedPrice.toFixed(2);
  const canPost      = !plan || plan.can_post;

  const shortWallet = walletAddress
    ? `${walletAddress.slice(0, 6)}···${walletAddress.slice(-4)}`
    : null;

  const exhibitionTypeLabel = EXHIBITION_TYPES.find(
    t => t.value === item.exhibitionForm.exhibition_type
  )?.label || '';

  const remainingThisMonth = plan && plan.posts_limit != null
    ? Math.max(plan.posts_limit - plan.posts_used, 0)
    : null;

  /* ── Batch summary / success screen ── */
  if (submitted) {
    const successCount = results.filter(r => r.ok).length;
    const failCount = results.length - successCount;

    return (
      <div className="up-success">
        <div className="up-success-icon">✦</div>
        <p className="up-success-title">
          {results.length === 0
            ? 'All pieces removed'
            : results.length === 1
              ? successCount
                ? (isGallery ? 'Exhibition listed.' : 'Published.')
                : 'Publish failed.'
              : `${successCount} of ${results.length} published`}
        </p>
        <p className="up-success-sub">
          {results.length === 0
            ? 'Nothing left to show here.'
            : failCount > 0
              ? `${failCount} piece${failCount !== 1 ? 's' : ''} failed — see details below.`
              : results.length > 1
                ? 'All pieces are live.'
                : 'Your artwork is live.'}
        </p>

        <div className="up-results-list">
          {results.map((r, i) => (
            <ResultCard
              key={i}
              r={r}
              index={i}
              isGallery={isGallery}
              onDeleted={(id) => setResults(prev => prev.filter(x => x.result?.id !== id))}
              onUpdated={(id, patch) => setResults(prev => prev.map(
                x => (x.result?.id === id ? { ...x, result: { ...x.result, ...patch } } : x)
              ))}
            />
          ))}
        </div>

        {plan && plan.posts_limit && (
          <p className="up-success-plan">
            {plan.posts_used} / {plan.posts_limit} posts used this month
            {plan.name === 'free' && (
              <span> · <a href="/pricing">Upgrade for more</a></span>
            )}
          </p>
        )}

        <button className="up-btn-ghost" onClick={reset}>
          {isGallery ? 'Add another exhibition' : 'List more pieces'}
        </button>
      </div>
    );
  }

  const isLastStep = step === STEPS.length - 1;

  return (
    <div className="up-page">
      <div className="up-shell">

        <p className="up-eyebrow">{isGallery ? 'Gallery — new listing' : 'New artwork'}</p>
        <h1 className="up-page-title">
          {isGallery ? 'Add an exhibition' : 'List your piece'}
        </h1>

        {!planLoading && (
          <PlanGateBanner
            plan={plan}
            onUpgrade={() => window.location.href = '/pricing'}
          />
        )}

        {plan && plan.posts_limit && canPost && (
          <div className="up-plan-usage">
            <span className="up-plan-name">{plan.name} plan</span>
            <span className="up-plan-count">
              {plan.posts_used} / {plan.posts_limit} posts
            </span>
            <div className="up-plan-bar">
              <div
                className="up-plan-bar-fill"
                style={{ width: `${(plan.posts_used / plan.posts_limit) * 100}%` }}
              />
            </div>
          </div>
        )}

        {/* ── Draft rail — one thumbnail per piece in this batch ── */}
        <DraftRail
          items={items}
          activeIdx={activeIdx}
          onSelect={selectItem}
          onAdd={addItem}
          onRemove={removeItem}
        />
        {items.length > 1 && (
          <p className="up-hint" style={{ marginTop: 2, marginBottom: 12 }}>
            Editing piece {activeIdx + 1} of {items.length} — each becomes its own post.
          </p>
        )}

        {remainingThisMonth !== null && canPost && items.length > remainingThisMonth && (
          <p className="up-warning">
            You have {remainingThisMonth} post{remainingThisMonth !== 1 ? 's' : ''} left this month —
            some of these {items.length} pieces may be rejected. <a href="/pricing">Upgrade</a> to publish them all.
          </p>
        )}

        <StepBar steps={STEPS} current={step} />

        <form className="up-form" onSubmit={handleSubmit}>

          {/* ══════ STEP 0 — Image + Title ══════ */}
          {step === 0 && (
            <>
              <div className="up-seg">
                <p className="up-lbl">
                  {isGallery ? 'Exhibition image' : 'Artwork image'}{' '}
                  <span className="up-req">*</span>
                </p>
                <div
                  className={`up-dz ${dragging ? 'is-dragging' : ''} ${item.imgLoaded ? 'has-image' : ''}`}
                  onDragOver={e => { e.preventDefault(); setDragging(true); }}
                  onDragLeave={() => setDragging(false)}
                  onDrop={onDrop}
                  onClick={() => fileRef.current.click()}
                >
                  {item.imgLoaded
                    ? <p className="up-dz-loaded">Image uploaded · click to change</p>
                    : <>
                        <div className="up-dz-ic"><IconImage /></div>
                        <p className="up-dz-lb">
                          {isGallery ? 'Drop a hero image for this exhibition' : 'Drop your artwork here'}
                        </p>
                        <p className="up-dz-sb">JPG, PNG, GIF · High resolution recommended</p>
                      </>}
                </div>
                <input ref={fileRef} type="file" accept="image/*,video/mp4"
                  style={{ display: 'none' }} onChange={e => handleFile(e.target.files[0])} />
              </div>

              <div className="up-seg">
                <p className="up-lbl">
                  {isGallery ? 'Artwork / work title' : 'Title'}{' '}
                  <span className="up-req">*</span>
                </p>
                <input className="up-inp" type="text" value={item.title}
                  onChange={e => updateItem(activeIdx, { title: e.target.value })}
                  placeholder={isGallery ? 'Name of the work or exhibition' : 'Name your piece'}
                  maxLength={255} />
              </div>
            </>
          )}

          {/* ══════ STEP 1 — Details ══════ */}
          {step === 1 && (
            <>
              <div className="up-seg">
                <p className="up-lbl">Description</p>
                <div className="up-field-wrap">
                  <textarea className="up-inp up-textarea" value={item.description}
                    onChange={e => updateItem(activeIdx, { description: e.target.value })}
                    placeholder={
                      isGallery
                        ? 'Exhibition overview, themes, featured artists…'
                        : 'Medium, process, concept — let the work speak…'
                    }
                    maxLength={800} rows={4} />
                  <span className="up-char-count">{item.description.length}/800</span>
                </div>
              </div>

              <div className="up-seg">
                <p className="up-lbl">Caption <span className="up-auto-badge">✦ AI generated</span></p>
                <textarea className="up-inp up-textarea up-caption-field"
                  value={item.caption}
                  placeholder="Auto-generated from your description…"
                  rows={2} readOnly />
              </div>

              {!isGallery && (
                <CreationDisclosure
                  value={item.creationDisclosure}
                  onChange={(creationDisclosure) => updateItem(activeIdx, { creationDisclosure })}
                />
              )}

              <div className="up-seg">
                <p className="up-lbl">Tags</p>
                <TagInput tags={item.tags} onChange={(tags) => updateItem(activeIdx, { tags })} />
                <p className="up-hint">{item.tags.length} / 12 tags</p>
              </div>
            </>
          )}

          {/* ══════ STEP 2 — Pricing (artist) / Exhibition (gallery) ══════ */}
          {step === 2 && (
            <>
              {!isGallery && (
                <div className="up-row2 up-seg">
                  <div>
                    <p className="up-lbl">Art type <span className="up-req">*</span></p>
                    <div className="up-select-wrap">
                      <select className="up-sel" value={item.artType}
                        onChange={e => updateItem(activeIdx, { artType: e.target.value })}>
                        <option value="">Select category</option>
                        <optgroup label="Fine & Traditional">
                          <option value="fine_arts">Fine Arts</option>
                          <option value="painting">Painting</option>
                          <option value="drawing_illustration">Drawing & Illustration</option>
                          <option value="sculpture">Sculpture</option>
                          <option value="printmaking">Printmaking</option>
                          <option value="ceramics_pottery">Ceramics & Pottery</option>
                        </optgroup>
                        <optgroup label="Digital & Modern">
                          <option value="digital_art">Digital Art</option>
                          <option value="graphic_design">Graphic Design</option>
                          <option value="3d_art_rendering">3D Art & Rendering</option>
                          <option value="animation_motion_graphics">Animation & Motion</option>
                          <option value="nft_crypto_art">NFT & Crypto Art</option>
                          <option value="generative_ai_art">Generative AI Art</option>
                        </optgroup>
                        <optgroup label="Lens & Screen">
                          <option value="photography_cinematics">Photography & Cinematics</option>
                          <option value="film_video">Film & Video</option>
                          <option value="visual_effects_vfx">Visual Effects (VFX)</option>
                        </optgroup>
                        <optgroup label="Conceptual">
                          <option value="abstract_art">Abstract Art</option>
                          <option value="conceptual_mixed_media">Conceptual & Mixed Media</option>
                          <option value="installation_art">Installation Art</option>
                          <option value="performance_art">Performance Art</option>
                        </optgroup>
                        <optgroup label="Street & Cultural">
                          <option value="street_art_graffiti">Street Art & Graffiti</option>
                          <option value="tattoo_art">Tattoo Art</option>
                          <option value="folk_traditional_art">Folk & Traditional Art</option>
                        </optgroup>
                      </select>
                      <span className="up-sel-arrow"><IconChevron /></span>
                    </div>
                  </div>
                  <div>
                    <p className="up-lbl">Price (USD) <span className="up-req">*</span></p>
                    <div className="up-price-wrap">
                      <span className="up-price-pre">$</span>
                      <input className="up-inp up-price-inp" type="number"
                        min="0" step="0.01" value={item.price}
                        onChange={e => updateItem(activeIdx, { price: e.target.value })} placeholder="0.00" />
                    </div>
                  </div>
                </div>
              )}

              {isGallery && (
                <div className="up-seg">
                  <p className="up-lbl">Price (USD) <span className="up-req">*</span></p>
                  <div className="up-price-wrap" style={{ maxWidth: 200 }}>
                    <span className="up-price-pre">$</span>
                    <input className="up-inp up-price-inp" type="number"
                      min="0" step="0.01" value={item.price}
                      onChange={e => updateItem(activeIdx, { price: e.target.value })} placeholder="0.00" />
                  </div>
                  <p className="up-hint">Ticket price, catalogue price, or 0 for free entry</p>
                </div>
              )}

              <div className="up-seg up-toggle-stack">
                <ToggleRow
                  label="Limited edition"
                  sub={
                    item.isLimitedEdition
                      ? 'Buyers will see how many copies are left until it sells out'
                      : 'Track a fixed number of copies for this piece'
                  }
                  value={item.isLimitedEdition}
                  onChange={(next) => updateItem(activeIdx, {
                    isLimitedEdition: next,
                    editionTotal: next ? item.editionTotal : '',
                  })}
                />
              </div>
              {item.isLimitedEdition && (
                <div className="up-seg">
                  <p className="up-lbl">Edition size <span className="up-req">*</span></p>
                  <input className="up-inp" type="number" min="1" step="1"
                    style={{ maxWidth: 140 }}
                    value={item.editionTotal}
                    onChange={e => updateItem(activeIdx, { editionTotal: e.target.value })}
                    placeholder="e.g. 10" />
                  <p className="up-hint">
                    {item.editionTotal
                      ? `Listed as "1 of ${item.editionTotal}" until sold out.`
                      : 'Total number of copies available.'}
                  </p>
                </div>
              )}

              {isGallery && (
                <ExhibitionFields
                  form={item.exhibitionForm}
                  onChange={(exhibitionForm) => updateItem(activeIdx, { exhibitionForm })}
                  errors={item.exhibitionErrors}
                />
              )}
            </>
          )}

          {/* ══════ STEP 3 — Blockchain (artist) / Availability (gallery) ══════ */}
          {step === 3 && (
            <>
              {!isGallery && (
                <>
                  <p className="up-section-title">Blockchain &amp; NFT</p>

                  <div className="up-seg">
                    <p className="up-lbl">Wallet</p>
                    {walletLoading ? (
                      <p className="up-hint">Checking wallet…</p>
                    ) : walletAddress ? (
                      <div className="up-wallet-status up-wallet-status--connected">
                        <span className="up-wallet-dot" />
                        <span className="up-wallet-addr">{shortWallet}</span>
                        <span className="up-wallet-label">Connected from your profile</span>
                      </div>
                    ) : (
                      <div className="up-wallet-status up-wallet-status--missing">
                        <span className="up-wallet-dot up-wallet-dot--missing" />
                        <span className="up-wallet-label">
                          No wallet on your profile —{' '}
                          <a href="/settings">add one in settings</a>
                        </span>
                      </div>
                    )}
                  </div>

                  <div className="up-seg">
                    <p className="up-lbl">Network</p>
                    <div className="up-chain-row">
                      {CHAINS.map(c => (
                        <div key={c.name}
                          className={`up-chain-opt ${item.chain === c.name ? 'is-active' : ''}`}
                          onClick={() => updateItem(activeIdx, { chain: c.name })}>
                          <div className="up-ch-dot" style={{ background: c.bg }}>{c.icon}</div>
                          <span>{c.name}</span>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="up-seg up-toggle-stack">
                    <ToggleRow
                      label="Mint as NFT"
                      sub={
                        walletAddress
                          ? 'Signs a lazy voucher — mints on-chain when sold, zero gas now'
                          : 'Add a wallet to your profile to enable minting'
                      }
                      value={item.isNFT}
                      disabled={!walletAddress}
                      onChange={(next) => {
                        if (!next) { updateItem(activeIdx, { isNFT: false }); return; }
                        if (!walletAddress) {
                          setError('No wallet address found on your profile. Add one in settings.');
                          return;
                        }
                        updateItem(activeIdx, { isNFT: true });
                      }}
                    />
                    <ToggleRow
                      label="List for sale"
                      sub="Makes this piece available to collectors"
                      value={item.isSale}
                      onChange={(isSale) => updateItem(activeIdx, { isSale })}
                    />
                  </div>

                  <div className="up-seg">
                    <p className="up-lbl">
                      Minting data
                      <span className="up-auto-badge">✦ Assigned on publish</span>
                    </p>
                    <div className="up-auto-grid">
                      {[
                        { label: 'Contract address', pending: item.isNFT ? 'Assigned on publish'  : 'Enable NFT above' },
                        { label: 'Token ID',         pending: item.isNFT ? 'Assigned when sold'   : 'Enable NFT above' },
                        { label: 'IPFS metadata',    pending: item.isNFT ? 'Pinned on publish'    : 'Enable NFT above' },
                        { label: 'Status',           pending: item.isNFT ? 'Voucher signed'       : '—'               },
                      ].map(({ label, pending }) => (
                        <div key={label} className="up-auto-field">
                          <div className="up-auto-field-label">{label}</div>
                          <div className="up-auto-field-val is-pending">{pending}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                </>
              )}

              {isGallery && (
                <>
                  <p className="up-section-title">Availability</p>
                  <div className="up-seg up-toggle-stack">
                    <ToggleRow
                      label="List for sale"
                      sub="Makes this exhibition / work available to enquire or purchase"
                      value={item.isSale}
                      onChange={(isSale) => updateItem(activeIdx, { isSale })}
                    />
                  </div>
                </>
              )}
            </>
          )}

          {/* ══════ STEP 4 — Review ══════ */}
          {isLastStep && (
            <>
              <p className="up-section-title">Feed preview</p>

              <div className="up-seg up-fp-preview">
                <div className={`up-fp-img ${item.imgLoaded ? 'has-image' : ''}`}>
                  {item.imgLoaded
                    ? <img src={item.imgUrl} alt="preview" />
                    : <FeedImagePlaceholder />}
                  <div className="up-fp-badges">
                    {item.isNFT  && <span className="up-fp-badge up-fp-badge--nft">NFT</span>}
                    {item.isSale && <span className="up-fp-badge up-fp-badge--sale">For sale</span>}
                    {item.isLimitedEdition && item.editionTotal && (
                      <span className="up-fp-badge up-fp-badge--edition">Edition of {item.editionTotal}</span>
                    )}
                    {isGallery && item.exhibitionForm.exhibition_type && (
                      <span className="up-fp-badge up-fp-badge--exhibition">
                        {EXHIBITION_TYPES.find(t => t.value === item.exhibitionForm.exhibition_type)?.label}
                      </span>
                    )}
                  </div>
                </div>
                <div className="up-fp-body">
                  {isGallery ? (
                    <>
                      <p className="up-fp-type">
                        {exhibitionTypeLabel || 'Exhibition'} · {item.exhibitionForm.venue || 'Venue TBC'}
                      </p>
                      <p className="up-fp-title">{item.title || 'Exhibition title'}</p>
                      {item.exhibitionForm.exhibition_title && (
                        <p className="up-fp-caption" style={{ fontStyle: 'normal', fontWeight: 500 }}>
                          {item.exhibitionForm.exhibition_title}
                        </p>
                      )}
                      <p className="up-fp-caption">{item.caption || 'Caption will appear once generated…'}</p>
                      {(item.exhibitionForm.exhibition_start || item.exhibitionForm.exhibition_end) && (
                        <p className="up-fp-caption" style={{ opacity: 0.6, fontSize: '0.75rem', marginTop: 4 }}>
                          {item.exhibitionForm.exhibition_start
                            ? new Date(item.exhibitionForm.exhibition_start).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
                            : 'TBC'}
                          {' — '}
                          {item.exhibitionForm.exhibition_end
                            ? new Date(item.exhibitionForm.exhibition_end).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
                            : 'TBC'}
                        </p>
                      )}
                      <div className="up-fp-meta">
                        <p className="up-fp-artist">
                          {item.exhibitionForm.curator ? `Curated by ${item.exhibitionForm.curator}` : 'by @your-gallery'}
                        </p>
                        <div>
                          <p className="up-fp-price">{priceDisplay}</p>
                          <p className="up-fp-price-sub">USD</p>
                        </div>
                      </div>
                    </>
                  ) : (
                    <>
                      <p className="up-fp-type">{artTypeLabel}</p>
                      <p className="up-fp-title">{item.title || 'Your artwork title'}</p>
                      <p className="up-fp-caption">{item.caption || 'Caption will appear here once generated…'}</p>
                      <div className="up-fp-meta">
                        <p className="up-fp-artist">by @you</p>
                        <div>
                          <p className="up-fp-price">{priceDisplay}</p>
                          <p className="up-fp-price-sub">USD</p>
                        </div>
                      </div>
                      <div className="up-fp-chain">
                        <div className="up-fp-chain-dot" />
                        <span className="up-fp-chain-txt">{item.chain} network</span>
                        <span className="up-fp-chain-addr">{shortWallet || '0x···'}</span>
                      </div>
                    </>
                  )}
                </div>
              </div>

              <p className="up-footer-note" style={{ marginTop: 8 }}>
                {item.imgLoaded ? 'Image ready' : 'No image'} · {item.tags.length} tag{item.tags.length !== 1 ? 's' : ''} · {item.isSale ? 'For sale' : 'Not for sale'}
                {item.isLimitedEdition && item.editionTotal ? ` · Edition of ${item.editionTotal}` : ''}
                {isGallery
                  ? item.exhibitionForm.exhibition_start
                    ? ` · Opens ${new Date(item.exhibitionForm.exhibition_start).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })}`
                    : ''
                  : ` · Network: ${item.chain}${item.isNFT ? ' · Lazy mint enabled' : ''}`}
                {plan && plan.posts_limit && (
                  <> · {plan.posts_used}/{plan.posts_limit} posts</>
                )}
                {items.length > 1 && <> · {items.length} pieces in this batch</>}
              </p>
            </>
          )}

          {error && <p className="up-error">{error}</p>}

          {/* ── Step navigation ── */}
          <div className="up-step-nav" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, marginTop: 20 }}>
            <div>
              {step > 0 && (
                <button type="button" className="up-btn-ghost" onClick={goBack}
                  style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                  <IconChevronBack /> Back
                </button>
              )}
            </div>
            <div>
              {!isLastStep ? (
                <button type="button" className="up-btn-pub" onClick={goNext}>
                  Continue
                </button>
              ) : (
                <button
                  type="submit"
                  className={`up-btn-pub ${submitting ? 'is-loading' : ''} ${!canPost ? 'is-locked' : ''}`}
                  disabled={submitting || !canPost}
                >
                  {submitting
                    ? <span className="up-spinner" />
                    : !canPost
                    ? <><IconLock /> Upgrade to post</>
                    : items.length > 1
                    ? `Publish ${items.length} pieces`
                    : isGallery ? 'Publish exhibition' : 'Publish & mint'}
                </button>
              )}
            </div>
          </div>
          {submitting && items.length > 1 && (
            <p className="up-hint" style={{ textAlign: 'right', marginTop: 6 }}>
              Publishing {submitProgress.done}/{submitProgress.total}…
            </p>
          )}

        </form>
      </div>
    </div>
  );
}