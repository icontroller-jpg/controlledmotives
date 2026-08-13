import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api';
import './AdminPage.css';

// ── Access guard ─────────────────────────────────────────────────────────
// Assumes the backend returns user_type: 'admin' for staff accounts (same
// field the rest of the app already reads via getUserType()). If your
// backend uses a different flag (e.g. is_staff on /api/me/), swap the
// check below — everything else in this file is unaffected.
function isAdmin() {
  return localStorage.getItem('user_type') === 'admin';
}

const ART_TYPES = [
  { value: 'painting',   label: 'Painting' },
  { value: 'photography', label: 'Photography' },
  { value: 'sculpture',  label: 'Sculpture' },
  { value: 'digital',    label: 'Digital' },
  { value: 'mixed_media', label: 'Mixed media' },
  { value: 'print',      label: 'Print' },
];

// ── Create Listing tab ──────────────────────────────────────────────────

const EMPTY_FORM = {
  title: '',
  description: '',
  price: '',
  art_type: 'digital',
  is_for_sale: true,
  edition_total: '',
  image: null,
};

function CreateListingTab() {
  const [form, setForm] = useState(EMPTY_FORM);
  const [preview, setPreview] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [status, setStatus] = useState(null); // null | 'ok' | 'error'
  const [errorMsg, setErrorMsg] = useState('');

  const setField = (key, value) => setForm(f => ({ ...f, [key]: value }));

  const handleImage = (e) => {
    const file = e.target.files?.[0] || null;
    setField('image', file);
    setPreview(file ? URL.createObjectURL(file) : null);
  };

  const reset = () => {
    setForm(EMPTY_FORM);
    setPreview(null);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!form.title.trim()) {
      setStatus('error');
      setErrorMsg('Title is required.');
      return;
    }
    if (!form.image) {
      setStatus('error');
      setErrorMsg('An image is required.');
      return;
    }

    setSubmitting(true);
    setStatus(null);

    const body = new FormData();
    body.append('title', form.title.trim());
    if (form.description.trim()) body.append('description', form.description.trim());
    if (form.price) body.append('price', form.price);
    body.append('art_type', form.art_type);
    body.append('is_for_sale', form.is_for_sale ? 'true' : 'false');
    if (form.edition_total) body.append('edition_total', form.edition_total);
    body.append('image', form.image);

    try {
      await api.uploadArtwork(body);
      setStatus('ok');
      reset();
    } catch (err) {
      setStatus('error');
      setErrorMsg(err.message || 'Could not create listing.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="admin-panel">
      <form className="admin-form" onSubmit={handleSubmit}>
        <div className="admin-form-grid">

          <div className="admin-field admin-field--image">
            <label className="admin-label">Image</label>
            <label className="admin-dropzone">
              {preview
                ? <img src={preview} alt="Preview" className="admin-dropzone-preview" />
                : <span className="admin-dropzone-hint">Choose a file</span>}
              <input type="file" accept="image/*" onChange={handleImage} hidden />
            </label>
          </div>

          <div className="admin-field">
            <label className="admin-label">Title</label>
            <input
              className="admin-input"
              value={form.title}
              onChange={e => setField('title', e.target.value)}
              placeholder="Untitled"
            />
          </div>

          <div className="admin-field">
            <label className="admin-label">Description</label>
            <textarea
              className="admin-input admin-textarea"
              value={form.description}
              onChange={e => setField('description', e.target.value)}
              rows={3}
            />
          </div>

          <div className="admin-field-row">
            <div className="admin-field">
              <label className="admin-label">Price</label>
              <input
                className="admin-input"
                type="number"
                min="0"
                step="0.01"
                value={form.price}
                onChange={e => setField('price', e.target.value)}
                placeholder="0.00"
              />
            </div>

            <div className="admin-field">
              <label className="admin-label">Medium</label>
              <select
                className="admin-input"
                value={form.art_type}
                onChange={e => setField('art_type', e.target.value)}
              >
                {ART_TYPES.map(t => (
                  <option key={t.value} value={t.value}>{t.label}</option>
                ))}
              </select>
            </div>

            <div className="admin-field">
              <label className="admin-label">Edition size</label>
              <input
                className="admin-input"
                type="number"
                min="1"
                value={form.edition_total}
                onChange={e => setField('edition_total', e.target.value)}
                placeholder="1 of 1"
              />
            </div>
          </div>

          <label className="admin-checkbox-row">
            <input
              type="checkbox"
              checked={form.is_for_sale}
              onChange={e => setField('is_for_sale', e.target.checked)}
            />
            List as for-sale immediately
          </label>

        </div>

        <div className="admin-form-actions">
          {status === 'ok' && <span className="admin-status admin-status--ok">Listing created</span>}
          {status === 'error' && <span className="admin-status admin-status--error">{errorMsg}</span>}
          <button className="admin-btn admin-btn--primary" type="submit" disabled={submitting}>
            {submitting ? 'Creating…' : 'Create listing'}
          </button>
        </div>
      </form>
    </div>
  );
}

// ── Post Moderation tab ─────────────────────────────────────────────────
//
// Needs backend support:
//   1. GET /api/admin/posts/          — all posts across all users
//   2. PATCH /api/posts/<id>/         — must allow staff to edit posts they
//      don't own (PostViewSet currently scopes partial_update to the
//      requesting user), and the Post serializer must accept `is_listed`.
//
// See api.js: adminGetAllPosts / api.updatePost.

function ModerationTab() {
  const [posts, setPosts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [pendingIds, setPendingIds] = useState(() => new Set());
  const [filter, setFilter] = useState('all'); // all | listed | unlisted

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    api.adminGetAllPosts()
      .then(data => {
        const items = Array.isArray(data) ? data : (data.results ?? []);
        setPosts(items);
      })
      .catch(err => setError(err.message || 'Could not load posts.'))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { load(); }, [load]);

  const toggleListing = async (post) => {
    const nextValue = !post.is_listed;
    setPendingIds(prev => new Set(prev).add(post.id));

    // optimistic update
    setPosts(prev => prev.map(p => p.id === post.id ? { ...p, is_listed: nextValue } : p));

    try {
      await api.updatePost(post.id, { is_listed: nextValue });
    } catch (err) {
      // revert on failure
      setPosts(prev => prev.map(p => p.id === post.id ? { ...p, is_listed: post.is_listed } : p));
      alert(err.message || 'Could not update listing status.');
    } finally {
      setPendingIds(prev => {
        const next = new Set(prev);
        next.delete(post.id);
        return next;
      });
    }
  };

  const visible = posts.filter(p => {
    if (filter === 'listed') return !!p.is_listed;
    if (filter === 'unlisted') return !p.is_listed;
    return true;
  });

  return (
    <div className="admin-panel">
      <div className="admin-toolbar">
        <div className="admin-filter-group">
          {['all', 'unlisted', 'listed'].map(f => (
            <button
              key={f}
              className={`admin-filter-btn${filter === f ? ' is-active' : ''}`}
              onClick={() => setFilter(f)}
            >
              {f === 'all' ? 'All' : f === 'unlisted' ? 'Not listed' : 'Listed'}
            </button>
          ))}
        </div>
        <button className="admin-btn admin-btn--ghost" onClick={load} disabled={loading}>
          {loading ? 'Refreshing…' : 'Refresh'}
        </button>
      </div>

      {loading && (
        <div className="admin-table-skeleton">
          {Array.from({ length: 5 }).map((_, i) => <div key={i} className="admin-row-skeleton" />)}
        </div>
      )}

      {!loading && error && (
        <div className="admin-empty admin-empty--error">
          <p>{error}</p>
          <button className="admin-btn admin-btn--ghost" onClick={load}>Try again</button>
        </div>
      )}

      {!loading && !error && visible.length === 0 && (
        <div className="admin-empty">
          <p>No posts match this filter.</p>
        </div>
      )}

      {!loading && !error && visible.length > 0 && (
        <div className="admin-table">
          <div className="admin-table-head">
            <span>Post</span>
            <span>User</span>
            <span>Status</span>
            <span></span>
          </div>
          {visible.map(post => {
            const pending = pendingIds.has(post.id);
            return (
              <div className="admin-table-row" key={post.id}>
                <div className="admin-post-cell">
                  <div className="admin-thumb">
                    {post.image_url
                      ? <img src={post.image_url} alt={post.title || 'Post'} />
                      : <div className="admin-thumb-placeholder" />}
                  </div>
                  <span className="admin-post-title">{post.title || 'Untitled'}</span>
                </div>
                <span className="admin-post-user">@{post.artist?.username || post.username || 'unknown'}</span>
                <span className={`admin-pill${post.is_listed ? ' admin-pill--listed' : ''}`}>
                  {post.is_listed ? 'Listed' : 'Not listed'}
                </span>
                <button
                  className={`admin-btn admin-btn--sm${post.is_listed ? ' admin-btn--danger' : ' admin-btn--primary'}`}
                  onClick={() => toggleListing(post)}
                  disabled={pending}
                >
                  {pending ? '…' : post.is_listed ? 'Unlist' : 'List as artwork'}
                </button>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

// ── Page shell ───────────────────────────────────────────────────────────

export default function AdminPage() {
  const navigate = useNavigate();
  const [tab, setTab] = useState('create');
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    if (!isAdmin()) {
      navigate('/', { replace: true });
      return;
    }
    setChecked(true);
  }, [navigate]);

  if (!checked) return null;

  return (
    <div className="admin-page">
      <header className="admin-header">
        <div>
          <p className="admin-eyebrow">Console</p>
          <h1 className="admin-title">Admin</h1>
        </div>
        <nav className="admin-tabs">
          <button
            className={`admin-tab${tab === 'create' ? ' is-active' : ''}`}
            onClick={() => setTab('create')}
          >
            Create listing
          </button>
          <button
            className={`admin-tab${tab === 'moderate' ? ' is-active' : ''}`}
            onClick={() => setTab('moderate')}
          >
            Post moderation
          </button>
        </nav>
      </header>

      <main className="admin-main">
        {tab === 'create' ? <CreateListingTab /> : <ModerationTab />}
      </main>
    </div>
  );
}