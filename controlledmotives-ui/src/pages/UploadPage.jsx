import { useState, useRef, useEffect } from 'react';
import { api } from '../api';
import './UploadPage.css';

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

/* ── Exhibition Fields (gallery only) ────────────────────────── */
function ExhibitionFields({ form, onChange, errors }) {
  const set = (key, val) => onChange({ ...form, [key]: val });

  return (
    <>
      <div className="up-divider" />
      <p className="up-section-title">Exhibition details</p>

      {/* Exhibition title */}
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

      {/* Exhibition type + curator */}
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

      {/* Venue + city */}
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

      {/* Dates */}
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

      {/* Press / catalogue notes */}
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

      {/* Admission + artist count */}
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

/* ── Main Page ────────────────────────────────────────────────── */
export default function UploadPage() {
  const [imgLoaded, setImgLoaded]   = useState(false);
  const [imgFile, setImgFile]       = useState(null);
  const [imgUrl, setImgUrl]         = useState('');
  const [title, setTitle]           = useState('');
  const [description, setDesc]      = useState('');
  const [caption, setCaption]       = useState('');
  const [artType, setArtType]       = useState('');
  const [price, setPrice]           = useState('');
  const [tags, setTags]             = useState([]);
  const [chain, setChain]           = useState('Ethereum');
  const [isNFT, setIsNFT]           = useState(false);
  const [isSale, setIsSale]         = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted]   = useState(false);
  const [error, setError]           = useState('');
  const [dragging, setDragging]     = useState(false);

  // ── User type detection ───────────────────────────────────────
  const [userType, setUserType]         = useState('artist'); // 'artist' | 'gallery'
  const [userTypeLoading, setUserTypeLoading] = useState(true);

  // ── Wallet from API, not MetaMask ────────────────────────────
  const [walletAddress, setWalletAddress] = useState('');
  const [walletLoading, setWalletLoading] = useState(true);

  // ── Real minting data from API response ──────────────────────
  const [mintResult, setMintResult] = useState(null);

  // ── Plan info ─────────────────────────────────────────────────
  const [plan, setPlan]               = useState(null);
  const [planLoading, setPlanLoading] = useState(true);

  // ── Exhibition form (gallery only) ────────────────────────────
  const [exhibitionForm, setExhibitionForm] = useState({
    exhibition_title: '',
    exhibition_type:  '',
    curator:          '',
    venue:            '',
    city:             '',
    exhibition_start: '',
    exhibition_end:   '',
    press_note:       '',
    admission:        '',
    artist_count:     '',
  });
  const [exhibitionErrors, setExhibitionErrors] = useState({});

  const fileRef         = useRef();
  const captionTimerRef = useRef();

  const isGallery = userType === 'gallery';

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

  // ── AI caption ───────────────────────────────────────────────
  useEffect(() => {
    if (description.length > 20) {
      setCaption('Generating…');
      clearTimeout(captionTimerRef.current);
      captionTimerRef.current = setTimeout(() => {
        setCaption(AI_CAPTIONS[Math.floor(Math.random() * AI_CAPTIONS.length)]);
      }, 900);
    } else {
      setCaption('');
    }
    return () => clearTimeout(captionTimerRef.current);
  }, [description]);

  const handleFile = async (file) => {
    if (!file || !file.type.startsWith('image/')) return;
    const url = await new Promise(res => {
      const r = new FileReader();
      r.onload = e => res(e.target.result);
      r.readAsDataURL(file);
    });
    setImgFile(file);
    setImgUrl(url);
    setImgLoaded(true);
  };

  const onDrop = (e) => {
    e.preventDefault();
    setDragging(false);
    handleFile(e.dataTransfer.files[0]);
  };

  // ── Validate exhibition fields ────────────────────────────────
  const validateExhibition = () => {
    const e = {};
    if (!exhibitionForm.exhibition_title.trim()) {
      e.exhibition_title = 'Exhibition title is required.';
    }
    if (
      exhibitionForm.exhibition_start &&
      exhibitionForm.exhibition_end &&
      exhibitionForm.exhibition_end < exhibitionForm.exhibition_start
    ) {
      e.exhibition_end = 'Closing date must be after opening date.';
    }
    return e;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();

    if (plan && !plan.can_post) {
      window.location.href = '/pricing';
      return;
    }

    if (!title.trim()) { setError('A title is required.'); return; }
    if (!imgFile)      { setError('An image is required.'); return; }
    if (!price)        { setError('Please set a price.'); return; }
    if (!artType && !isGallery) { setError('Please select an art type.'); return; }

    // Validate exhibition fields for gallery users
    if (isGallery) {
      const exErrors = validateExhibition();
      if (Object.keys(exErrors).length) {
        setExhibitionErrors(exErrors);
        setError('Please fix the exhibition details.');
        return;
      }
      setExhibitionErrors({});
    }

    setError('');
    setSubmitting(true);

    try {
      const formData = new FormData();
      formData.append('title',       title);
      formData.append('description', description);
      formData.append('images',      imgFile);
      formData.append('price',       price);
      formData.append('art_type',    artType || 'fine_arts');
      formData.append('blockchain',  chain.toLowerCase());
      formData.append('is_nft',      isNFT ? 'true' : 'false');
      formData.append('is_for_sale', isSale ? 'true' : 'false');

      // Wallet comes from the user's profile, not MetaMask
      if (isNFT && walletAddress) {
        formData.append('blockchain_address', walletAddress);
      }

      // Append gallery/exhibition-specific fields
      if (isGallery) {
        const ef = exhibitionForm;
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

      const result = await api.createPost(formData);

      setMintResult({
        contractAddr: result.blockchain_address || '—',
        txId:         result.transaction_id     || '—',
        tokenId:      result.token_id           || '—',
        mintDate:     result.mint_date
          ? new Date(result.mint_date).toLocaleDateString('en-GB', {
              day: 'numeric', month: 'short', year: 'numeric'
            })
          : '—',
        mintStatus:   result.mint_status        || 'pending',
        tokenUri:     result.token_uri          || null,
        mintError:    result.mint_error         || null,
      });

      setSubmitted(true);

    } catch (err) {
      if (err.message?.includes('403')) {
        setError('Post limit reached. Redirecting to pricing…');
        setTimeout(() => { window.location.href = '/pricing'; }, 1500);
        return;
      }
      setError(err.message || 'Something went wrong. Please try again.');
    } finally {
      setSubmitting(false);
    }
  };

  const reset = () => {
    setImgLoaded(false); setImgFile(null); setImgUrl('');
    setTitle(''); setDesc(''); setCaption(''); setArtType('');
    setPrice(''); setTags([]); setChain('Ethereum');
    setIsNFT(false); setIsSale(true); setSubmitted(false);
    setMintResult(null); setError('');
    setExhibitionForm({
      exhibition_title: '', exhibition_type: '', curator: '',
      venue: '', city: '', exhibition_start: '', exhibition_end: '',
      press_note: '', admission: '', artist_count: '',
    });
    setExhibitionErrors({});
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
  }[artType] || '— select art type —';

  const parsedPrice  = parseFloat(price);
  const priceDisplay = isNaN(parsedPrice) ? '$—' : '$' + parsedPrice.toFixed(2);
  const canPost      = !plan || plan.can_post;

  // Wallet display — shortened for UI
  const shortWallet = walletAddress
    ? `${walletAddress.slice(0, 6)}···${walletAddress.slice(-4)}`
    : null;

  // Exhibition type label for feed preview
  const exhibitionTypeLabel = EXHIBITION_TYPES.find(
    t => t.value === exhibitionForm.exhibition_type
  )?.label || '';

  /* ── Success screen ── */
  if (submitted && mintResult) return (
    <div className="up-success">
      <div className="up-success-icon">✦</div>
      <p className="up-success-title">
        {isGallery
          ? 'Exhibition listed.'
          : mintResult.mintStatus === 'voucher_ready' ? 'Listed.' : 'Published.'}
      </p>
      <p className="up-success-sub">
        {isGallery
          ? `"${exhibitionForm.exhibition_title || title}" is live on your gallery page.`
          : mintResult.mintStatus === 'voucher_ready'
          ? 'Your artwork is live. NFT mints when a collector buys.'
          : mintResult.mintStatus === 'minted'
          ? 'Your artwork is live and minted on-chain.'
          : 'Your artwork is live.'}
      </p>

      <div className="up-success-meta">
        {(isGallery ? [
          { label: 'Exhibition',  value: exhibitionForm.exhibition_title || title },
          { label: 'Venue',       value: exhibitionForm.venue || '—' },
          { label: 'Opens',       value: exhibitionForm.exhibition_start
              ? new Date(exhibitionForm.exhibition_start).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
              : '—' },
          { label: 'Closes',      value: exhibitionForm.exhibition_end
              ? new Date(exhibitionForm.exhibition_end).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
              : '—' },
        ] : [
          { label: 'Contract',    value: mintResult.contractAddr },
          { label: 'Token ID',    value: mintResult.tokenId },
          { label: 'Status',      value: mintResult.mintStatus },
          { label: 'IPFS',        value: mintResult.tokenUri
              ? <a href={mintResult.tokenUri} target="_blank" rel="noreferrer">View metadata ↗</a>
              : '—' },
        ]).map(({ label, value }) => (
          <div key={label} className="up-success-row">
            <span className="up-success-label">{label}</span>
            <span className="up-success-val">{value || '—'}</span>
          </div>
        ))}
      </div>

      {mintResult.mintError && (
        <p className="up-mint-error">⚠️ Voucher note: {mintResult.mintError}</p>
      )}

      {plan && plan.posts_limit && (
        <p className="up-success-plan">
          {plan.posts_used} / {plan.posts_limit} posts used this month
          {plan.name === 'free' && (
            <span> · <a href="/pricing">Upgrade for more</a></span>
          )}
        </p>
      )}

      <button className="up-btn-ghost" onClick={reset}>
        {isGallery ? 'Add another exhibition' : 'List another piece'}
      </button>
    </div>
  );

  return (
    <div className="up-page">
      <div className="up-shell">

        <p className="up-eyebrow">{isGallery ? 'Gallery — new listing' : 'New artwork'}</p>
        <h1 className="up-page-title">
          {isGallery ? 'Add an exhibition' : 'List your piece'}
        </h1>

        {/* ── Plan gate banner ── */}
        {!planLoading && (
          <PlanGateBanner
            plan={plan}
            onUpgrade={() => window.location.href = '/pricing'}
          />
        )}

        {/* ── Plan usage indicator ── */}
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

        <form className="up-form" onSubmit={handleSubmit}>

          {/* ── Image drop zone ── */}
          <div className="up-seg">
            <p className="up-lbl">
              {isGallery ? 'Exhibition image' : 'Artwork image'}{' '}
              <span className="up-req">*</span>
            </p>
            <div
              className={`up-dz ${dragging ? 'is-dragging' : ''} ${imgLoaded ? 'has-image' : ''}`}
              onDragOver={e => { e.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
              onClick={() => fileRef.current.click()}
            >
              {imgLoaded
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

          {/* ── Title ── */}
          <div className="up-seg">
            <p className="up-lbl">
              {isGallery ? 'Artwork / work title' : 'Title'}{' '}
              <span className="up-req">*</span>
            </p>
            <input className="up-inp" type="text" value={title}
              onChange={e => setTitle(e.target.value)}
              placeholder={isGallery ? 'Name of the work or exhibition' : 'Name your piece'}
              maxLength={255} />
          </div>

          {/* ── Description ── */}
          <div className="up-seg">
            <p className="up-lbl">Description</p>
            <div className="up-field-wrap">
              <textarea className="up-inp up-textarea" value={description}
                onChange={e => setDesc(e.target.value)}
                placeholder={
                  isGallery
                    ? 'Exhibition overview, themes, featured artists…'
                    : 'Medium, process, concept — let the work speak…'
                }
                maxLength={800} rows={4} />
              <span className="up-char-count">{description.length}/800</span>
            </div>
          </div>

          {/* ── AI Caption ── */}
          <div className="up-seg">
            <p className="up-lbl">Caption <span className="up-auto-badge">✦ AI generated</span></p>
            <textarea className="up-inp up-textarea up-caption-field"
              value={caption}
              placeholder="Auto-generated from your description…"
              rows={2} readOnly />
          </div>

          {/* ── Art Type + Price — artists only ── */}
          {!isGallery && (
            <div className="up-row2 up-seg">
              <div>
                <p className="up-lbl">Art type <span className="up-req">*</span></p>
                <div className="up-select-wrap">
                  <select className="up-sel" value={artType} onChange={e => setArtType(e.target.value)}>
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
                    min="0" step="0.01" value={price}
                    onChange={e => setPrice(e.target.value)} placeholder="0.00" />
                </div>
              </div>
            </div>
          )}

          {/* ── Price only — galleries ── */}
          {isGallery && (
            <div className="up-seg">
              <p className="up-lbl">Price (USD) <span className="up-req">*</span></p>
              <div className="up-price-wrap" style={{ maxWidth: 200 }}>
                <span className="up-price-pre">$</span>
                <input className="up-inp up-price-inp" type="number"
                  min="0" step="0.01" value={price}
                  onChange={e => setPrice(e.target.value)} placeholder="0.00" />
              </div>
              <p className="up-hint">Ticket price, catalogue price, or 0 for free entry</p>
            </div>
          )}

          {/* ── Tags ── */}
          <div className="up-seg">
            <p className="up-lbl">Tags</p>
            <TagInput tags={tags} onChange={setTags} />
            <p className="up-hint">{tags.length} / 12 tags</p>
          </div>

          {/* ── Exhibition fields (gallery only) ── */}
          {isGallery && (
            <ExhibitionFields
              form={exhibitionForm}
              onChange={setExhibitionForm}
              errors={exhibitionErrors}
            />
          )}

          {/* ── Blockchain section — artists only ── */}
          {!isGallery && (
            <>
              <div className="up-divider" />
              <p className="up-section-title">Blockchain &amp; NFT</p>

              {/* ── Wallet status ── */}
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

              {/* ── Chain selector ── */}
              <div className="up-seg">
                <p className="up-lbl">Network</p>
                <div className="up-chain-row">
                  {CHAINS.map(c => (
                    <div key={c.name}
                      className={`up-chain-opt ${chain === c.name ? 'is-active' : ''}`}
                      onClick={() => setChain(c.name)}>
                      <div className="up-ch-dot" style={{ background: c.bg }}>{c.icon}</div>
                      <span>{c.name}</span>
                    </div>
                  ))}
                </div>
              </div>

              {/* ── Toggles ── */}
              <div className="up-seg up-toggle-stack">
                <ToggleRow
                  label="Mint as NFT"
                  sub={
                    walletAddress
                      ? 'Signs a lazy voucher — mints on-chain when sold, zero gas now'
                      : 'Add a wallet to your profile to enable minting'
                  }
                  value={isNFT}
                  disabled={!walletAddress}
                  onChange={(next) => {
                    if (!next) { setIsNFT(false); return; }
                    if (!walletAddress) {
                      setError('No wallet address found on your profile. Add one in settings.');
                      return;
                    }
                    setIsNFT(true);
                  }}
                />
                <ToggleRow
                  label="List for sale"
                  sub="Makes this piece available to collectors"
                  value={isSale}
                  onChange={setIsSale}
                />
              </div>

              {/* ── Auto-populated blockchain fields ── */}
              <div className="up-seg">
                <p className="up-lbl">
                  Minting data
                  <span className="up-auto-badge">✦ Assigned on publish</span>
                </p>
                <div className="up-auto-grid">
                  {[
                    { label: 'Contract address', pending: isNFT ? 'Assigned on publish'  : 'Enable NFT above' },
                    { label: 'Token ID',         pending: isNFT ? 'Assigned when sold'   : 'Enable NFT above' },
                    { label: 'IPFS metadata',    pending: isNFT ? 'Pinned on publish'    : 'Enable NFT above' },
                    { label: 'Status',           pending: isNFT ? 'Voucher signed'       : '—'               },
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

          {/* ── For sale toggle — galleries (no NFT) ── */}
          {isGallery && (
            <>
              <div className="up-divider" />
              <p className="up-section-title">Availability</p>
              <div className="up-seg up-toggle-stack">
                <ToggleRow
                  label="List for sale"
                  sub="Makes this exhibition / work available to enquire or purchase"
                  value={isSale}
                  onChange={setIsSale}
                />
              </div>
            </>
          )}

          <div className="up-divider" />
          <p className="up-section-title">Feed preview</p>

          <div className="up-seg up-fp-preview">
            <div className={`up-fp-img ${imgLoaded ? 'has-image' : ''}`}>
              {imgLoaded
                ? <img src={imgUrl} alt="preview" />
                : <FeedImagePlaceholder />}
              <div className="up-fp-badges">
                {isNFT  && <span className="up-fp-badge up-fp-badge--nft">NFT</span>}
                {isSale && <span className="up-fp-badge up-fp-badge--sale">For sale</span>}
                {isGallery && exhibitionForm.exhibition_type && (
                  <span className="up-fp-badge up-fp-badge--exhibition">
                    {EXHIBITION_TYPES.find(t => t.value === exhibitionForm.exhibition_type)?.label}
                  </span>
                )}
              </div>
            </div>
            <div className="up-fp-body">
              {isGallery ? (
                <>
                  <p className="up-fp-type">
                    {exhibitionTypeLabel || 'Exhibition'} · {exhibitionForm.venue || 'Venue TBC'}
                  </p>
                  <p className="up-fp-title">{title || 'Exhibition title'}</p>
                  {exhibitionForm.exhibition_title && (
                    <p className="up-fp-caption" style={{ fontStyle: 'normal', fontWeight: 500 }}>
                      {exhibitionForm.exhibition_title}
                    </p>
                  )}
                  <p className="up-fp-caption">{caption || 'Caption will appear once generated…'}</p>
                  {(exhibitionForm.exhibition_start || exhibitionForm.exhibition_end) && (
                    <p className="up-fp-caption" style={{ opacity: 0.6, fontSize: '0.75rem', marginTop: 4 }}>
                      {exhibitionForm.exhibition_start
                        ? new Date(exhibitionForm.exhibition_start).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
                        : 'TBC'}
                      {' — '}
                      {exhibitionForm.exhibition_end
                        ? new Date(exhibitionForm.exhibition_end).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
                        : 'TBC'}
                    </p>
                  )}
                  <div className="up-fp-meta">
                    <p className="up-fp-artist">
                      {exhibitionForm.curator ? `Curated by ${exhibitionForm.curator}` : 'by @your-gallery'}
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
                  <p className="up-fp-title">{title || 'Your artwork title'}</p>
                  <p className="up-fp-caption">{caption || 'Caption will appear here once generated…'}</p>
                  <div className="up-fp-meta">
                    <p className="up-fp-artist">by @you</p>
                    <div>
                      <p className="up-fp-price">{priceDisplay}</p>
                      <p className="up-fp-price-sub">USD</p>
                    </div>
                  </div>
                  <div className="up-fp-chain">
                    <div className="up-fp-chain-dot" />
                    <span className="up-fp-chain-txt">{chain} network</span>
                    <span className="up-fp-chain-addr">{shortWallet || '0x···'}</span>
                  </div>
                </>
              )}
            </div>
          </div>

          <div style={{ height: 36 }} />

          {error && <p className="up-error">{error}</p>}

          {/* ── Footer ── */}
          <div className="up-footer">
            <p className="up-footer-note">
              {imgLoaded ? 'Image ready' : 'No image'} · {tags.length} tag{tags.length !== 1 ? 's' : ''} · {isSale ? 'For sale' : 'Not for sale'}
              {isGallery
                ? exhibitionForm.exhibition_start
                  ? ` · Opens ${new Date(exhibitionForm.exhibition_start).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })}`
                  : ''
                : `\nNetwork: ${chain}${isNFT ? ' · Lazy mint enabled' : ''}`}
              {plan && plan.posts_limit && (
                <> · {plan.posts_used}/{plan.posts_limit} posts</>
              )}
            </p>
            <button
              type="submit"
              className={`up-btn-pub ${submitting ? 'is-loading' : ''} ${!canPost ? 'is-locked' : ''}`}
              disabled={submitting || !canPost}
            >
              {submitting
                ? <span className="up-spinner" />
                : !canPost
                ? <><IconLock /> Upgrade to post</>
                : isGallery ? 'Publish exhibition' : 'Publish & mint'}
            </button>
          </div>

        </form>
      </div>
    </div>
  );
}