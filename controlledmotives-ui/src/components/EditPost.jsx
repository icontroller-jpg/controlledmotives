import { useState, useEffect } from 'react';
import { useParams, useNavigate, useSearchParams, Link } from 'react-router-dom';

import { api } from '../api';

import './EditPost.css';


const ART_TYPE_OPTIONS = [
  { value: 'fine_arts',                label: 'Fine Arts' },
  { value: 'photography_cinematics',   label: 'Photography / Cinematics' },
  { value: 'abstract_art',             label: 'Abstract Art' },
  { value: 'conceptual_mixed_media',   label: 'Conceptual / Mixed Media' },
  { value: 'fashion_wearable_art',     label: 'Fashion / Wearable Art' },
];

const EXHIBITION_TYPE_OPTIONS = [
  { value: 'solo',      label: 'Solo exhibition' },
  { value: 'group',     label: 'Group exhibition' },
  { value: 'curated',   label: 'Curated show' },
  { value: 'art_fair',  label: 'Art fair' },
  { value: 'pop_up',    label: 'Pop-up' },
  { value: 'virtual',   label: 'Virtual / online' },
  { value: 'permanent', label: 'Permanent collection' },
  { value: 'auction',   label: 'Auction / sale' },
];

const ADMISSION_OPTIONS = [
  { value: 'free',       label: 'Free entry' },
  { value: 'ticketed',   label: 'Ticketed' },
  { value: 'invitation', label: 'By invitation' },
  { value: 'members',    label: 'Members only' },
];

function getCurrentUsername() {
  return typeof window !== 'undefined' ? localStorage.getItem('username') : null;
}

function resolveArtistUsername(artist) {
  if (!artist) return null;
  return typeof artist === 'object' ? artist.username || null : artist;
}

// Trims an ISO datetime down to what a <input type="date"> control expects.
function toDateInputValue(value) {
  if (!value) return '';
  return String(value).slice(0, 10);
}

export default function EditPost() {
  const { postId } = useParams();
  const navigate = useNavigate();

  // 'artwork' = curated platform catalogue (Home, Gallery); 'post' = a
  // user's own upload (Profile). CollectorCard's OwnerMenu now appends
  // this on the URL (?type=artwork|post) since Post and Artwork are
  // separate Django models/id-spaces — without it there's no way to
  // know which endpoint postId actually belongs to. Defaults to 'post'
  // for any older link that doesn't carry the param.
  const [searchParams] = useSearchParams();
  const contentType = searchParams.get('type') === 'artwork' ? 'artwork' : 'post';
  const isArtwork = contentType === 'artwork';

  const [loading, setLoading]   = useState(true);
  const [saving, setSaving]     = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError]       = useState('');
  const [notAuthorized, setNotAuthorized] = useState(false);

  const [post, setPost] = useState(null);
  const [form, setForm] = useState(null);

  useEffect(() => {
    let cancelled = false;

    (async () => {
      setLoading(true);
      setError('');
      try {
        const data = isArtwork
          ? await api.getArtwork(postId)
          : await api.getPost(postId);
        if (cancelled) return;

        const owner = resolveArtistUsername(data.artist);
        if (owner && owner !== getCurrentUsername()) {
          setNotAuthorized(true);
          setPost(data);
          setLoading(false);
          return;
        }

        setPost(data);
        setForm({
          title:             data.title || '',
          description:       data.description ?? data.content ?? '',
          price:             data.price ?? '',
          is_for_sale:       !!data.is_for_sale,

          // Artist / artwork fields
          art_type:          data.art_type || '',

          // Exhibition / gallery fields — Post-only; Artwork has no
          // exhibition_title, so isExhibition below naturally stays
          // false whenever contentType is 'artwork'.
          exhibition_title:  data.exhibition_title || '',
          exhibition_type:   data.exhibition_type || '',
          curator:           data.curator || '',
          venue:             data.venue || '',
          city:              data.city || '',
          exhibition_start:  toDateInputValue(data.exhibition_start),
          exhibition_end:    toDateInputValue(data.exhibition_end),
          press_note:        data.press_note || '',
          admission:         data.admission || '',
          artist_count:      data.artist_count ?? '',
        });
      } catch (err) {
        if (!cancelled) {
          setError(
            err.message ||
            `Could not load this ${isArtwork ? 'artwork' : 'post'}.`
          );
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => { cancelled = true; };
  }, [postId, isArtwork]);

  const isExhibition = !!post?.exhibition_title;

  const updateField = (field) => (event) => {
    const value = event.target.type === 'checkbox' ? event.target.checked : event.target.value;
    setForm((prev) => ({ ...prev, [field]: value }));
  };

  const handleSave = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError('');

    const payload = {
      title:       form.title.trim(),
      description: form.description.trim(),
      is_for_sale: form.is_for_sale,
    };

    if (form.price !== '') {
      const priceNum = parseFloat(form.price);
      if (Number.isNaN(priceNum) || priceNum < 0) {
        setError('Price must be a valid non-negative number.');
        setSaving(false);
        return;
      }
      payload.price = priceNum;
    }

    if (isExhibition) {
      payload.exhibition_title = form.exhibition_title.trim();
      payload.exhibition_type  = form.exhibition_type || null;
      payload.curator          = form.curator.trim() || null;
      payload.venue            = form.venue.trim() || null;
      payload.city             = form.city.trim() || null;
      payload.exhibition_start = form.exhibition_start || null;
      payload.exhibition_end   = form.exhibition_end || null;
      payload.press_note       = form.press_note.trim() || null;
      payload.admission        = form.admission || null;
      payload.artist_count     = form.artist_count !== '' ? parseInt(form.artist_count, 10) : null;

      if (payload.exhibition_start && payload.exhibition_end && payload.exhibition_end < payload.exhibition_start) {
        setError('Exhibition end date must be on or after the start date.');
        setSaving(false);
        return;
      }
    } else {
      payload.art_type = form.art_type;
    }

    try {
      if (isArtwork) {
        await api.updateArtwork(postId, payload);
      } else {
        await api.updatePost(postId, payload);
      }
      navigate(-1);
    } catch (err) {
      setError(err.message || 'Could not save changes.');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    const label = isArtwork ? 'artwork' : 'post';
    if (!window.confirm(`Delete this ${label}? This cannot be undone.`)) return;
    setDeleting(true);
    setError('');
    try {
      if (isArtwork) {
        await api.deleteArtwork(postId);
      } else {
        await api.deletePost(postId);
      }
      navigate(-1);
    } catch (err) {
      setError(err.message || `Could not delete this ${label}.`);
      setDeleting(false);
    }
  };

  if (loading) {
    return (
      <div className="edit-post edit-post--center">
        <span className="edit-post__spinner" />
      </div>
    );
  }

  if (error && !post) {
    return (
      <div className="edit-post edit-post--center">
        <p className="edit-post__error">{error}</p>
        <Link className="edit-post__back-link" to="/">Return home</Link>
      </div>
    );
  }

  if (notAuthorized) {
    return (
      <div className="edit-post edit-post--center">
        <p className="edit-post__error">
          You don't have permission to edit this {isArtwork ? 'artwork' : 'post'}.
        </p>
        <Link className="edit-post__back-link" to="/">Return home</Link>
      </div>
    );
  }

  return (
    <div className="edit-post">

      <div className="edit-post__header">
        <div>
          <p className="edit-post__eyebrow">
            {isExhibition ? 'Exhibition' : 'Artwork'}
          </p>
          <h1 className="edit-post__title">
            Edit {isExhibition ? 'exhibition' : (isArtwork ? 'artwork' : 'post')}
          </h1>
        </div>

        <button className="edit-post__close" onClick={() => navigate(-1)} aria-label="Close">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" width="18" height="18">
            <path d="M18 6L6 18M6 6l12 12" strokeLinecap="round" />
          </svg>
        </button>
      </div>

      <div className="edit-post__divider" />

      <form className="edit-post__form" onSubmit={handleSave}>

        {isExhibition && (
          <div className="edit-post__field">
            <label>Exhibition title</label>
            <input
              type="text"
              value={form.exhibition_title}
              onChange={updateField('exhibition_title')}
              required
            />
          </div>
        )}

        <div className="edit-post__field">
          <label>{isExhibition ? 'Work title (optional)' : 'Title'}</label>
          <input
            type="text"
            value={form.title}
            onChange={updateField('title')}
            required={!isExhibition}
          />
        </div>

        <div className="edit-post__field">
          <label>Description</label>
          <textarea
            rows={4}
            value={form.description}
            onChange={updateField('description')}
          />
        </div>

        {isExhibition ? (
          <>
            <div className="edit-post__section-label">Exhibition details</div>

            <div className="edit-post__row">
              <div className="edit-post__field">
                <label>Exhibition type</label>
                <select value={form.exhibition_type} onChange={updateField('exhibition_type')}>
                  <option value="">—</option>
                  {EXHIBITION_TYPE_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>{opt.label}</option>
                  ))}
                </select>
              </div>

              <div className="edit-post__field">
                <label>Admission</label>
                <select value={form.admission} onChange={updateField('admission')}>
                  <option value="">—</option>
                  {ADMISSION_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>{opt.label}</option>
                  ))}
                </select>
              </div>
            </div>

            <div className="edit-post__field">
              <label>Curator</label>
              <input type="text" value={form.curator} onChange={updateField('curator')} />
            </div>

            <div className="edit-post__row">
              <div className="edit-post__field">
                <label>Venue</label>
                <input type="text" value={form.venue} onChange={updateField('venue')} />
              </div>
              <div className="edit-post__field">
                <label>City</label>
                <input type="text" value={form.city} onChange={updateField('city')} />
              </div>
            </div>

            <div className="edit-post__row">
              <div className="edit-post__field">
                <label>Start date</label>
                <input type="date" value={form.exhibition_start} onChange={updateField('exhibition_start')} />
              </div>
              <div className="edit-post__field">
                <label>End date</label>
                <input type="date" value={form.exhibition_end} onChange={updateField('exhibition_end')} />
              </div>
            </div>

            <div className="edit-post__field">
              <label>Number of artists</label>
              <input
                type="number"
                min="0"
                value={form.artist_count}
                onChange={updateField('artist_count')}
              />
            </div>

            <div className="edit-post__field">
              <label>Press note</label>
              <textarea
                rows={3}
                value={form.press_note}
                onChange={updateField('press_note')}
              />
            </div>
          </>
        ) : (
          <div className="edit-post__field">
            <label>Medium</label>
            <select value={form.art_type} onChange={updateField('art_type')} required>
              <option value="">Select a medium…</option>
              {ART_TYPE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>{opt.label}</option>
              ))}
            </select>
          </div>
        )}

        <div className="edit-post__section-label">
          {isExhibition ? 'Tickets' : 'Sale'}
        </div>

        <div className="edit-post__row">
          <div className="edit-post__field">
            <label>{isExhibition ? 'Ticket price' : 'Price'}</label>
            <div className="edit-post__price-input">
              <span className="edit-post__price-symbol">£</span>
              <input
                type="number"
                min="0"
                step="0.01"
                value={form.price}
                onChange={updateField('price')}
                placeholder="0.00"
              />
            </div>
          </div>

          <div className="edit-post__field edit-post__field--checkbox">
            <label className="edit-post__checkbox-label">
              <input
                type="checkbox"
                checked={form.is_for_sale}
                onChange={updateField('is_for_sale')}
              />
              <span className="edit-post__checkbox-box" aria-hidden="true">
                <svg viewBox="0 0 16 16" width="10" height="10" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M3 8.5L6.2 11.5L13 4" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </span>
              {isExhibition ? 'Tickets on sale' : 'Listed for sale'}
            </label>
          </div>
        </div>

        {error && <p className="edit-post__error">{error}</p>}

        <div className="edit-post__actions">
          <button
            type="button"
            className="edit-post__btn edit-post__btn--danger"
            onClick={handleDelete}
            disabled={deleting || saving}
          >
            {deleting ? 'Deleting…' : 'Delete'}
          </button>

          <div className="edit-post__actions-right">
            <button
              type="button"
              className="edit-post__btn edit-post__btn--ghost"
              onClick={() => navigate(-1)}
              disabled={saving || deleting}
            >
              Cancel
            </button>
            <button
              type="submit"
              className="edit-post__btn edit-post__btn--primary"
              disabled={saving || deleting}
            >
              {saving ? 'Saving…' : 'Save changes'}
            </button>
          </div>
        </div>

      </form>
    </div>
  );
}