import { useState, useRef, useCallback, useEffect } from 'react';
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
  <svg width="10" height="6" viewBox="0 0 10 6" fill="none" xmlns="http://www.w3.org/2000/svg">
    <path d="M1 1l4 4 4-4" stroke="#ccc" strokeWidth="1.2" strokeLinecap="round" />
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

/* ── Tag Input ────────────────────────────────────────────────── */
function TagInput({ tags, onChange }) {
  const [input, setInput] = useState('');

  const add = (val) => {
    const clean = val.trim().toLowerCase().replace(/\s+/g, '-');
    if (clean && !tags.includes(clean) && tags.length < 12) {
      onChange([...tags, clean]);
    }
    setInput('');
  };

  const handleKey = (e) => {
    if (['Enter', ',', ' '].includes(e.key)) {
      e.preventDefault();
      add(input);
    }
    if (e.key === 'Backspace' && !input && tags.length) {
      onChange(tags.slice(0, -1));
    }
  };

  return (
    <div className="up-tag-field">
      {tags.map((t) => (
        <span key={t} className="up-tag">
          {t}
          <button type="button" onClick={() => onChange(tags.filter(x => x !== t))}>
            <IconX />
          </button>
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
function ToggleRow({ label, sub, value, onChange }) {
  return (
    <div className="up-toggle-row" onClick={() => onChange(!value)}>
      <div>
        <div className="up-toggle-label">{label}</div>
        <div className="up-toggle-sub">{sub}</div>
      </div>
      <div className={`up-toggle ${value ? 'is-on' : ''}`} />
    </div>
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
  const [contractAddr, setContractAddr] = useState('');
  const [txId, setTxId]             = useState('');
  const [tokenId, setTokenId]       = useState('');
  const [mintDate, setMintDate]     = useState('');
  const [error, setError]           = useState('');
  const [dragging, setDragging]     = useState(false);
  const fileRef = useRef();
  const captionTimerRef = useRef();

  /* AI caption generation */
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
    const file = e.dataTransfer.files[0];
    handleFile(file);
  };

const handleSubmit = async (e) => {
  e.preventDefault();
  if (!title.trim())  { setError('A title is required.'); return; }
  if (!imgFile)       { setError('An image is required.'); return; }
  if (!price)         { setError('Please set a price.'); return; }
  if (!artType)       { setError('Please select an art type.'); return; }
  setError('');
  setSubmitting(true);

  try {
    const formData = new FormData();
    formData.append('title', title);
    formData.append('description', description);
    formData.append('images', imgFile);
    formData.append('price', price);
    formData.append('art_type', artType);
    formData.append('blockchain', chain.toLowerCase());
    formData.append('is_nft', 'true');

    formData.append('is_for_sale', isSale);

    const result = await api.createPost(formData);

    const now = new Date();
    setContractAddr('0x7f4e…a3c1');
    setTxId('0xb2f9…8d44');
    setTokenId('#' + Math.floor(Math.random() * 9000 + 1000));
    setMintDate(now.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }));
    setSubmitted(true);
  } catch (err) {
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
    setContractAddr(''); setTxId(''); setTokenId(''); setMintDate('');
  };

  /* Art type label for feed preview */
  const artTypeLabel = {
    fine_arts: 'Fine Arts', painting: 'Painting', drawing_illustration: 'Drawing & Illustration',
    sculpture: 'Sculpture', printmaking: 'Printmaking', ceramics_pottery: 'Ceramics & Pottery',
    digital_art: 'Digital Art', graphic_design: 'Graphic Design', '3d_art_rendering': '3D Art & Rendering',
    animation_motion_graphics: 'Animation & Motion', nft_crypto_art: 'NFT & Crypto Art',
    generative_ai_art: 'Generative AI Art', photography_cinematics: 'Photography & Cinematics',
    film_video: 'Film & Video', visual_effects_vfx: 'Visual Effects (VFX)',
    abstract_art: 'Abstract Art', conceptual_mixed_media: 'Conceptual & Mixed Media',
    installation_art: 'Installation Art', performance_art: 'Performance Art',
    street_art_graffiti: 'Street Art & Graffiti', tattoo_art: 'Tattoo Art',
    folk_traditional_art: 'Folk & Traditional Art',
  }[artType] || '— select art type —';

  const parsedPrice = parseFloat(price);
  const priceDisplay = isNaN(parsedPrice) ? '$—' : '$' + parsedPrice.toFixed(2);

  if (submitted) return (
    <div className="up-success">
      <div className="up-success-icon">✦</div>
      <p className="up-success-title">Listed.</p>
      <p className="up-success-sub">Your artwork is live.<br />Blockchain confirmation in ~30 seconds.</p>
      <button className="up-btn-ghost" onClick={reset}>List another piece</button>
    </div>
  );

  return (
    <div className="up-page">
      <div className="up-shell">

        <p className="up-eyebrow">New artwork</p>
        <h1 className="up-page-title">List your piece</h1>

        <form className="up-form" onSubmit={handleSubmit}>

          {/* ── Image drop zone ── */}
          <div className="up-seg">
            <p className="up-lbl">Artwork image <span className="up-req">*</span></p>
            <div
              className={`up-dz ${dragging ? 'is-dragging' : ''} ${imgLoaded ? 'has-image' : ''}`}
              onDragOver={e => { e.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
              onClick={() => fileRef.current.click()}
            >
              {imgLoaded ? (
                <p className="up-dz-loaded">Image uploaded · click to change</p>
              ) : (
                <>
                  <div className="up-dz-ic"><IconImage /></div>
                  <p className="up-dz-lb">Drop your artwork here</p>
                  <p className="up-dz-sb">JPG, PNG, GIF, MP4 · High resolution recommended</p>
                </>
              )}
            </div>
            <input
              ref={fileRef}
              type="file"
              accept="image/*,video/mp4"
              style={{ display: 'none' }}
              onChange={e => handleFile(e.target.files[0])}
            />
          </div>

          {/* ── Title ── */}
          <div className="up-seg">
            <p className="up-lbl">Title <span className="up-req">*</span></p>
            <input
              className="up-inp"
              type="text"
              value={title}
              onChange={e => setTitle(e.target.value)}
              placeholder="Name your piece"
              maxLength={255}
            />
          </div>

          {/* ── Description ── */}
          <div className="up-seg">
            <p className="up-lbl">Description <span className="up-req">*</span></p>
            <div className="up-field-wrap">
              <textarea
                className="up-inp up-textarea"
                value={description}
                onChange={e => setDesc(e.target.value)}
                placeholder="Medium, process, concept — let the work speak…"
                maxLength={800}
                rows={4}
              />
              <span className="up-char-count">{description.length}/800</span>
            </div>
          </div>

          {/* ── AI Caption ── */}
          <div className="up-seg">
            <p className="up-lbl">
              Caption
              <span className="up-auto-badge">✦ AI generated</span>
            </p>
            <textarea
              className="up-inp up-textarea up-caption-field"
              value={caption}
              placeholder="Auto-generated from your title and description…"
              rows={2}
              readOnly
            />
          </div>

          {/* ── Art Type + Price ── */}
          <div className="up-row2 up-seg">
            <div>
              <p className="up-lbl">Art type <span className="up-req">*</span></p>
              <div className="up-select-wrap">
                <select
                  className="up-sel"
                  value={artType}
                  onChange={e => setArtType(e.target.value)}
                >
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
                <input
                  className="up-inp up-price-inp"
                  type="number"
                  min="0"
                  step="0.01"
                  value={price}
                  onChange={e => setPrice(e.target.value)}
                  placeholder="0.00"
                />
              </div>
            </div>
          </div>

          {/* ── Tags ── */}
          <div className="up-seg">
            <p className="up-lbl">Tags</p>
            <TagInput tags={tags} onChange={setTags} />
            <p className="up-hint">{tags.length} / 12 tags</p>
          </div>

          {/* ── Divider ── */}
          <div className="up-divider" />
          <p className="up-section-title">Blockchain &amp; NFT</p>

          {/* ── Chain selector ── */}
          <div className="up-seg">
            <p className="up-lbl">Network</p>
            <div className="up-chain-row">
              {CHAINS.map(c => (
                <div
                  key={c.name}
                  className={`up-chain-opt ${chain === c.name ? 'is-active' : ''}`}
                  onClick={() => setChain(c.name)}
                >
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
              sub="Creates an on-chain token for this artwork"
              value={isNFT}
              onChange={setIsNFT}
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
              Auto-populated on mint
              <span className="up-auto-badge">✦ Blockchain assigned</span>
            </p>
            <div className="up-auto-grid">
              {[
                { label: 'Contract address', value: contractAddr, pending: 'Assigned after mint' },
                { label: 'Transaction ID',   value: txId,         pending: 'Assigned after mint' },
                { label: 'Token ID',         value: tokenId,      pending: 'Assigned after mint' },
                { label: 'Mint date',        value: mintDate,     pending: 'On publish' },
              ].map(({ label, value, pending }) => (
                <div key={label} className="up-auto-field">
                  <div className="up-auto-field-label">{label}</div>
                  <div className={`up-auto-field-val ${!value ? 'is-pending' : ''}`}>
                    {value || pending}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* ── Divider + Feed Preview ── */}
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
              </div>
            </div>
            <div className="up-fp-body">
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
                <span className="up-fp-chain-addr">0x···</span>
              </div>
            </div>
          </div>

          <div style={{ height: 36 }} />

          {error && <p className="up-error">{error}</p>}

          {/* ── Footer ── */}
          <div className="up-footer">
            <p className="up-footer-note">
              {imgLoaded ? 'Image ready' : 'No image'} · {tags.length} tag{tags.length !== 1 ? 's' : ''} · {isSale ? 'For sale' : 'Not for sale'}
              <br />
              Network: {chain}{isNFT ? ' · Minting as NFT' : ''}
            </p>
            <button
              type="submit"
              className={`up-btn-pub ${submitting ? 'is-loading' : ''}`}
              disabled={submitting}
            >
              {submitting ? <span className="up-spinner" /> : 'Publish & mint'}
            </button>
          </div>

        </form>
      </div>
    </div>
  );
}