import { useState, useRef, useEffect, useCallback } from 'react';
import { api } from '../api';
import './StoriesUpload.css';

const BASE = import.meta.env.VITE_API_URL ?? '';

const GENRES = [
  'All', 'Hip-Hop', 'R&B', 'Pop', 'Afrobeats',
  'Electronic', 'Rock', 'Jazz', 'Classical', 'Gospel', 'Reggae',
];

const GENRE_HINTS = {
  'Hip-Hop':    'hip hop',
  'R&B':        'r&b soul',
  'Afrobeats':  'afrobeats',
  'Electronic': 'electronic dance',
  'Rock':       'rock',
  'Jazz':       'jazz',
  'Classical':  'classical',
  'Gospel':     'gospel',
  'Reggae':     'reggae',
};

const PREVIEW_DURATION = 30;
const CLIP_DURATION = 15;

const STEPS = ['Media', 'Compose'];

// ─── Personalization ────────────────────────────────────────────────────────
// Backed by UserSettings on the server (profiles/views.py: music_preference /
// record_music_selection). Both calls are best-effort background calls.

// iTunes' primaryGenreName vocabulary doesn't line up with our genre chips,
// so normalize to the nearest chip before recording a pick.
const GENRE_ALIASES = {
  'african':            'Afrobeats',
  'afrobeat':           'Afrobeats',
  'afrobeats':          'Afrobeats',
  'world':              'Afrobeats',
  'zimbabwean':         'Afrobeats',
  'amapiano':           'Afrobeats',
  'reggae':             'Reggae',
  'dancehall':          'Reggae',
  'hip-hop/rap':        'Hip-Hop',
  'hip hop':            'Hip-Hop',
  'r&b/soul':           'R&B',
  'r&b':                'R&B',
  'electronic':         'Electronic',
  'dance':              'Electronic',
  'rock':               'Rock',
  'jazz':               'Jazz',
  'classical':          'Classical',
  'christian & gospel': 'Gospel',
  'gospel':             'Gospel',
  'pop':                'Pop',
};

function normalizeGenre(raw) {
  if (!raw) return null;
  const key = raw.trim().toLowerCase();
  if (GENRE_ALIASES[key]) return GENRE_ALIASES[key];
  const partial = Object.keys(GENRE_ALIASES).find(k => key.includes(k));
  return partial ? GENRE_ALIASES[partial] : raw;
}

function topGenre(genreCounts, recent) {
  // Weight what the user just did more than the lifetime tally.
  const recentGenres = (recent || [])
    .slice(0, 5)
    .map(t => normalizeGenre(t.genre))
    .filter(Boolean);

  if (recentGenres.length) {
    const recentCounts = {};
    recentGenres.forEach(g => { recentCounts[g] = (recentCounts[g] || 0) + 1; });
    const [topRecentGenre, topRecentCount] =
      Object.entries(recentCounts).sort((a, b) => b[1] - a[1])[0];
    if (topRecentCount >= 2) return topRecentGenre;
  }

  const entries = Object.entries(genreCounts || {}).filter(([g]) => g && g !== 'All');
  if (!entries.length) return recentGenres[0] || 'All';
  entries.sort((a, b) => b[1] - a[1]);
  return entries[0][0];
}

async function searchiTunes(query, genre) {
  let term = query.trim();
  if (!term && genre !== 'All') term = GENRE_HINTS[genre] || genre;
  if (!term) term = 'top hits';

  const params = new URLSearchParams({ term, genre });
  const res = await fetch(`${BASE}/api/stories/itunes-search/?${params}`);
  if (!res.ok) throw new Error(`Search failed ${res.status}`);
  const data = await res.json();

  return (data.results || [])
    .filter(t => t.previewUrl)
    .map(t => ({
      id:          t.trackId,
      name:        t.trackName,
      artist_name: t.artistName,
      album_name:  t.collectionName || '',
      album_image: (t.artworkUrl100 || '').replace('100x100bb', '500x500bb'),
      audio:       t.previewUrl,
      duration:    PREVIEW_DURATION,
      itunes_url:  t.trackViewUrl || null,
      genre:       t.primaryGenreName || '',
    }));
}

async function getGeniusUrl(trackName, artistName) {
  try {
    const params = new URLSearchParams({ q: `${trackName} ${artistName}` });
    const res = await fetch(`${BASE}/api/stories/genius-search/?${params}`);
    if (!res.ok) return null;
    const data = await res.json();
    return data.url || null;
  } catch {
    return null;
  }
}

// ─── Helpers ───────────────────────────────────────────────────────────────
function fmt(s) {
  const secs = Math.max(0, Math.floor(s));
  return `${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, '0')}`;
}

// ─── Waveform scrubber ─────────────────────────────────────────────────────
function WaveformScrubber({ track, startTime, onChange }) {
  const canvasRef = useRef(null);
  const barsRef   = useRef([]);
  const dragging  = useRef(false);
  const duration  = track.duration || PREVIEW_DURATION;

  const genBars = useCallback((n = 80) => {
    const b = [];
    for (let i = 0; i < n; i++) {
      const t = i / n;
      b.push(Math.max(0.06, Math.min(1,
        0.45
        + Math.sin(t * Math.PI * 7)  * 0.28
        + Math.sin(t * Math.PI * 19) * 0.12
        + (Math.random() - 0.5)      * 0.3
      )));
    }
    return b;
  }, []);

  const draw = useCallback((st) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx   = canvas.getContext('2d');
    const W     = canvas.width;
    const H     = canvas.height;
    const bars  = barsRef.current;
    if (!bars.length) return;
    const bw    = W / bars.length;
    const clipW = Math.round((CLIP_DURATION / duration) * W);
    const clipX = Math.round((st / duration) * W);

    ctx.clearRect(0, 0, W, H);
    bars.forEach((amp, i) => {
      const x      = i * bw;
      const bh     = Math.max(3, amp * H * 0.82);
      const y      = (H - bh) / 2;
      const inClip = x >= clipX && x <= clipX + clipW;
      // Selected clip in ink, everything else in a soft warm grey.
      ctx.fillStyle = inClip ? '#111110' : '#d9d8d2';
      ctx.beginPath();
      ctx.roundRect(x + 1, y, Math.max(1.5, bw - 2), bh, 2);
      ctx.fill();
    });
    // clip boundary handles
    ctx.fillStyle = '#3a7fff';
    ctx.fillRect(clipX, 0, 2, H);
    ctx.fillRect(clipX + clipW - 2, 0, 2, H);
  }, [duration]);

  useEffect(() => {
    barsRef.current = genBars();
    draw(startTime);
  }, [track.id]); // eslint-disable-line

  useEffect(() => { draw(startTime); }, [startTime, draw]);

  const posToTime = useCallback((clientX) => {
    const rect  = canvasRef.current.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
    return Math.min(ratio * duration, Math.max(0, duration - CLIP_DURATION));
  }, [duration]);

  const onMouseDown = (e) => { dragging.current = true;  onChange(posToTime(e.clientX)); };
  const onMouseMove = (e) => { if (dragging.current) onChange(posToTime(e.clientX)); };

  useEffect(() => {
    const up = () => { dragging.current = false; };
    window.addEventListener('mouseup', up);
    return () => window.removeEventListener('mouseup', up);
  }, []);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const onTouchStart = (e) => {
      dragging.current = true;
      onChange(posToTime(e.touches[0].clientX));
    };
    const onTouchMove = (e) => {
      if (!dragging.current) return;
      e.preventDefault();
      onChange(posToTime(e.touches[0].clientX));
    };
    const onTouchEnd = () => { dragging.current = false; };

    canvas.addEventListener('touchstart', onTouchStart, { passive: true });
    canvas.addEventListener('touchmove',  onTouchMove,  { passive: false });
    canvas.addEventListener('touchend',   onTouchEnd,   { passive: true });
    return () => {
      canvas.removeEventListener('touchstart', onTouchStart);
      canvas.removeEventListener('touchmove',  onTouchMove);
      canvas.removeEventListener('touchend',   onTouchEnd);
    };
  }, [posToTime, onChange]);

  return (
    <canvas
      ref={canvasRef}
      width={340}
      height={56}
      className="wf-canvas"
      onMouseDown={onMouseDown}
      onMouseMove={onMouseMove}
      style={{ cursor: 'col-resize', touchAction: 'none' }}
    />
  );
}

// ─── Music Picker ──────────────────────────────────────────────────────────
function MusicPicker({ onSelect, onClose }) {
  const [query,     setQuery]     = useState('');
  const [genre,     setGenre]     = useState('All');
  const [tracks,    setTracks]    = useState([]);
  const [loading,   setLoading]   = useState(false);
  const [error,     setError]     = useState(null);
  const [picked,    setPicked]    = useState(null);
  const [startTime, setStartTime] = useState(0);
  const [playingId, setPlayingId] = useState(null);
  const [geniusUrl, setGeniusUrl] = useState(null);

  const [recent, setRecent] = useState([]);
  const genreAppliedRef     = useRef(false);
  const userTouchedGenreRef = useRef(false);

  const audioRef  = useRef(null);
  const debounceT = useRef(null);

  const search = useCallback(async (q, g) => {
    setLoading(true);
    setError(null);
    try {
      const results = await searchiTunes(q, g);
      setTracks(results);
      if (results.length === 0) setError('No tracks found — try a different search.');
    } catch (err) {
      console.error('iTunes error:', err);
      setTracks([]);
      setError('Could not load tracks. Check your connection.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    search('', 'All');

    let cancelled = false;
    api.getMusicPreference()
      .then(data => {
        if (cancelled) return;
        const recentList = Array.isArray(data?.recent) ? data.recent : [];
        setRecent(recentList);
        const preferred = topGenre(data?.genre_counts, recentList);
        if (!genreAppliedRef.current && !userTouchedGenreRef.current && preferred !== 'All') {
          genreAppliedRef.current = true;
          setGenre(preferred);
          search('', preferred);
        }
      })
      .catch(() => {});

    return () => { cancelled = true; };
  }, []); // eslint-disable-line

  const handleQuery = (e) => {
    const v = e.target.value;
    setQuery(v);
    clearTimeout(debounceT.current);
    debounceT.current = setTimeout(() => {
      if (v.trim() === '' || v.trim().length >= 2) search(v, genre);
    }, 450);
  };

  const handleGenre = (g) => {
    userTouchedGenreRef.current = true;
    setGenre(g);
    search(query, g);
  };

  const togglePlay = (track) => {
    const audio = audioRef.current;
    if (!audio) return;
    if (playingId === track.id) {
      audio.pause();
      setPlayingId(null);
    } else {
      audio.src = track.audio;
      audio.currentTime = picked?.id === track.id ? startTime : 0;
      audio.play().catch(err => console.warn('Play blocked:', err));
      setPlayingId(track.id);
    }
  };

  const pickTrack = (track) => {
    if (picked?.id === track.id) return;
    setPicked(track);
    setStartTime(0);
    setGeniusUrl(null);
    const audio = audioRef.current;
    if (audio) {
      audio.src = track.audio;
      audio.currentTime = 0;
      audio.play().catch(err => console.warn('Play blocked:', err));
      setPlayingId(track.id);
    }
    getGeniusUrl(track.name, track.artist_name).then(url => setGeniusUrl(url));
  };

  const handleStartTime = (t) => {
    setStartTime(t);
    if (playingId === picked?.id && audioRef.current) {
      audioRef.current.currentTime = t;
    }
  };

  const handleConfirm = () => {
    if (!picked) return;
    api.recordMusicSelection({
      id:           picked.id,
      name:         picked.name,
      artist_name:  picked.artist_name,
      album_image:  picked.album_image,
      audio:        picked.audio,
      duration:     picked.duration,
      genre:        genre !== 'All' ? genre : (normalizeGenre(picked.genre) || picked.genre || null),
      itunes_url:   picked.itunes_url,
    }).catch(() => {});
    onSelect({ ...picked, startTime, geniusUrl });
  };

  useEffect(() => () => {
    audioRef.current?.pause();
    clearTimeout(debounceT.current);
  }, []);

  const showRecent = !query.trim() && recent.length > 0;

  return (
    <div className="mp-overlay" onClick={e => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="mp-panel">
        <audio ref={audioRef} onEnded={() => setPlayingId(null)} />

        <div className="mp-head">
          <span className="mp-title">Add music</span>
          <button className="mp-x" onClick={onClose} aria-label="Close">✕</button>
        </div>

        <div className="mp-search-row">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor"
            strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"
            style={{ flexShrink: 0, color: '#b0afa9' }}>
            <circle cx="11" cy="11" r="7"/><path d="M16.5 16.5l4 4"/>
          </svg>
          <input
            className="mp-search"
            type="text"
            placeholder="Search songs or artists…"
            value={query}
            onChange={handleQuery}
          />
        </div>

        <div className="mp-genres">
          {GENRES.map(g => (
            <button
              key={g}
              className={`mp-chip${genre === g ? ' mp-chip--on' : ''}`}
              onClick={() => handleGenre(g)}
            >
              {g}
            </button>
          ))}
        </div>

        {showRecent && (
          <div className="mp-recent">
            <span className="mp-recent-label">Recently used</span>
            <div className="mp-recent-list">
              {recent.map(t => (
                <button
                  key={t.id}
                  className="mp-recent-chip"
                  onClick={() => pickTrack(t)}
                  title={`${t.name} · ${t.artist_name}`}
                >
                  <span className="mp-recent-art">
                    {t.album_image
                      ? <img src={t.album_image} alt="" />
                      : <span className="mp-art-fb">♪</span>}
                  </span>
                  <span className="mp-recent-name">{t.name}</span>
                </button>
              ))}
            </div>
          </div>
        )}

        <div className="mp-list">
          {loading && Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="mp-skel" style={{ animationDelay: `${i * 0.07}s` }} />
          ))}
          {!loading && error && <p className="mp-empty">{error}</p>}
          {!loading && !error && tracks.map(track => {
            const isActive  = picked?.id === track.id;
            const isPlaying = playingId === track.id;
            return (
              <div
                key={track.id}
                className={`mp-track${isActive ? ' mp-track--on' : ''}`}
                onClick={() => pickTrack(track)}
              >
                <div className="mp-art">
                  {track.album_image
                    ? <img src={track.album_image} alt="" />
                    : <div className="mp-art-fb">♪</div>}
                </div>
                <div className="mp-meta">
                  <p className="mp-name">{track.name}</p>
                  <p className="mp-artist">{track.artist_name}</p>
                  {track.genre && <p className="mp-genre-tag">{track.genre}</p>}
                </div>
                <span className="mp-dur">{fmt(track.duration)}</span>
                <button
                  className="mp-play-btn"
                  aria-label={isPlaying ? 'Pause' : 'Play'}
                  onClick={e => { e.stopPropagation(); togglePlay(track); }}
                >
                  {isPlaying
                    ? <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor">
                        <rect x="6" y="4" width="4" height="16"/>
                        <rect x="14" y="4" width="4" height="16"/>
                      </svg>
                    : <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor">
                        <path d="M8 5v14l11-7z"/>
                      </svg>}
                </button>
              </div>
            );
          })}
        </div>

        {picked && (
          <div className="mp-scrubber">
            <div className="mp-scrubber-head">
              <div className="mp-scrubber-track">
                <div className="mp-scrubber-art">
                  {picked.album_image
                    ? <img src={picked.album_image} alt="" />
                    : <div className="mp-art-fb">♪</div>}
                </div>
                <div>
                  <p className="mp-name" style={{ marginBottom: 2 }}>{picked.name}</p>
                  <p className="mp-artist">{picked.artist_name}</p>
                  {geniusUrl && (
                    <a className="mp-genius-link" href={geniusUrl} target="_blank" rel="noreferrer">
                      View lyrics on Genius ↗
                    </a>
                  )}
                </div>
              </div>
              <span className="mp-clip-label">
                {fmt(startTime)} – {fmt(Math.min(startTime + CLIP_DURATION, picked.duration))}
              </span>
            </div>
            <p className="mp-scrubber-hint">Drag to choose your 15‑second clip</p>
            <WaveformScrubber track={picked} startTime={startTime} onChange={handleStartTime} />
            <div className="mp-scrubber-times">
              <span>0:00</span>
              <span>{fmt(picked.duration)}</span>
            </div>
          </div>
        )}

        <div className="mp-footer">
          <p className="mp-credit">
            Previews via{' '}
            <a href="https://music.apple.com" target="_blank" rel="noreferrer">Apple Music</a>
            {geniusUrl && (
              <> · Lyrics via{' '}
                <a href="https://genius.com" target="_blank" rel="noreferrer">Genius</a>
              </>
            )}
          </p>
          <button className="mp-confirm" disabled={!picked} onClick={handleConfirm}>
            {picked ? 'Use this clip' : 'Select a track'}
          </button>
        </div>
      </div>
    </div>
  );
}

// ─── Story Upload (3-step flow) ────────────────────────────────────────────
export default function StoryUpload({ onComplete, onClose }) {
  const [step,          setStep]          = useState(1);
  const [file,          setFile]          = useState(null);
  const [preview,       setPreview]       = useState(null);
  const [caption,       setCaption]       = useState('');
  const [uploading,     setUploading]     = useState(false);
  const [error,         setError]         = useState(null);
  const [selectedMusic, setSelectedMusic] = useState(null);
  const [showPicker,    setShowPicker]    = useState(false);
  const inputRef = useRef();

  const isVideo = !!file?.type.startsWith('video');

  // Free the blob URL when it's replaced or the composer closes.
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);

  const handleFile = (f) => {
    if (!f) return;
    setFile(f);
    setPreview(URL.createObjectURL(f));
  };

  const handleDrop = (e) => {
    e.preventDefault();
    handleFile(e.dataTransfer.files[0]);
  };

  const clearFile = () => { setFile(null); setPreview(null); };

  const handleMusicSelect = (track) => {
    setSelectedMusic(track);
    setShowPicker(false);
  };

  const canNext = !!file;

  const goNext = () => { if (canNext && step < STEPS.length) setStep(step + 1); };
  const goBack = () => { if (step > 1 && !uploading) setStep(step - 1); };

  const handleSubmit = async () => {
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      const form = new FormData();
      form.append('media',          file);
      form.append('media_type',     isVideo ? 'video' : 'image');
      form.append('caption',        caption);
      form.append('story_duration', isVideo ? '15' : '10');

      if (selectedMusic) {
        form.append('music_title',      selectedMusic.name);
        form.append('music_artist',     selectedMusic.artist_name);
        form.append('music_url',        selectedMusic.audio);
        form.append('music_art',        selectedMusic.album_image || '');
        form.append('music_start_time', String(Math.round(selectedMusic.startTime ?? 0)));
        form.append('music_duration',   String(CLIP_DURATION));
        if (selectedMusic.geniusUrl) {
          form.append('music_lyrics_url', selectedMusic.geniusUrl);
        }
      }

      const story = await api.uploadStory(form);
      setUploading(false);
      onComplete(story);
    } catch (err) {
      setError(err.message || 'Upload failed');
      setUploading(false);
    }
  };

  // Whole image is always visible (contain); a blurred copy fills the
  // 9:16 frame behind it so nothing is cropped and nothing looks empty.
  const mediaEl = (cls) => (
    isVideo
      ? <video src={preview} className={cls} autoPlay muted loop playsInline />
      : <>
          <div className="su-backdrop" style={{ backgroundImage: `url(${preview})` }} />
          <img src={preview} alt="Story preview" className={cls} />
        </>
  );

  return (
    <>
      {showPicker && (
        <MusicPicker onSelect={handleMusicSelect} onClose={() => setShowPicker(false)} />
      )}

      <div className="su-page">
        {/* Top bar */}
        <div className="su-topbar">
          <button className="su-back" onClick={onClose} aria-label="Close">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor"
              strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M18 6L6 18M6 6l12 12"/>
            </svg>
            <span className="su-back-text">Close</span>
          </button>
          <span className="su-topbar-title">New story</span>
          <span className="su-step-count">{step} / {STEPS.length}</span>
        </div>

        {/* Stepper */}
        <ol className="su-stepper" aria-label="Progress">
          {STEPS.map((label, i) => {
            const n = i + 1;
            const state = n < step ? 'done' : n === step ? 'on' : '';
            return (
              <li key={label} className={`su-stepper-item${state ? ` su-stepper-item--${state}` : ''}`}
                  aria-current={n === step ? 'step' : undefined}>
                <span className="su-stepper-dot">
                  {n < step ? '✓' : n}
                </span>
                <span className="su-stepper-label">{label}</span>
              </li>
            );
          })}
        </ol>

        {/* Body */}
        <div className="su-body">
          {/* ── Step 1: Media ── */}
          {step === 1 && (
            <div className="su-card">
              <div className="su-stage">
                <div className="su-frame">
                  {!preview ? (
                    <div
                      className="su-dropzone"
                      onDragOver={e => e.preventDefault()}
                      onDrop={handleDrop}
                      onClick={() => inputRef.current.click()}
                    >
                      <div className="su-drop-icon">↑</div>
                      <p>Drag a photo or video here</p>
                      <span>or click to browse</span>
                    </div>
                  ) : (
                    <div className="su-preview-wrap">{mediaEl('su-preview')}</div>
                  )}
                </div>
              </div>

              <div className="su-side">
                <h2 className="su-side-title">{file ? 'Looking good' : 'Choose your photo or video'}</h2>
                <p className="su-side-text">
                  {file
                    ? 'Next, add a caption and a song, and see exactly how your story will look.'
                    : 'Pick something from your device. You can add a caption and music in the next step.'}
                </p>

                {file && (
                  <ul className="su-file">
                    <li><span>File</span><b title={file.name}>{file.name}</b></li>
                    <li><span>Type</span><b>{isVideo ? 'Video' : 'Photo'}</b></li>
                    <li><span>Size</span><b>{(file.size / (1024 * 1024)).toFixed(1)} MB</b></li>
                    <li><span>Plays for</span><b>{isVideo ? '15' : '10'} seconds</b></li>
                  </ul>
                )}

                <button className="su-btn su-btn--ghost su-pick"
                  onClick={() => (file ? clearFile() : inputRef.current.click())}>
                  {file ? 'Choose a different file' : 'Choose file'}
                </button>
                <p className="su-help">JPG, PNG, WebP or MP4</p>
                <input
                  ref={inputRef}
                  type="file"
                  accept="image/jpeg,image/png,image/webp,video/mp4,video/quicktime"
                  style={{ display: 'none' }}
                  onChange={e => handleFile(e.target.files[0])}
                />
              </div>
            </div>
          )}

          {/* ── Step 2: Compose (live preview + controls) ── */}
          {step === 2 && (
            <div className="su-card">
              <div className="su-stage">
              <div className="su-frame su-frame--live">
                <div className="su-preview-wrap">
                  {mediaEl('su-preview')}
                  {(caption || selectedMusic) && (
                    <div className="su-overlay">
                      {selectedMusic && (
                        <div className="su-overlay-music">
                          <span className="su-overlay-art">
                            {selectedMusic.album_image
                              ? <img src={selectedMusic.album_image} alt="" />
                              : '♪'}
                          </span>
                          <span className="su-overlay-meta">
                            <b>{selectedMusic.name}</b>
                            <i>{selectedMusic.artist_name}</i>
                          </span>
                        </div>
                      )}
                      {caption && <p className="su-overlay-caption">{caption}</p>}
                    </div>
                  )}
                </div>
              </div>
              </div>

              <div className="su-side su-controls">
                <h2 className="su-side-title">Make it yours</h2>
                <p className="su-side-text">Everything you add shows up on the preview as you go.</p>
                <label className="su-field-label" htmlFor="su-caption">Caption</label>
                <input
                  id="su-caption"
                  type="text"
                  placeholder="Say something about this moment…"
                  value={caption}
                  maxLength={200}
                  onChange={e => setCaption(e.target.value)}
                  className="su-caption-field"
                />
                <span className="su-count">{caption.length}/200</span>

                <p className="su-field-label">Music</p>
                {selectedMusic ? (
                  <div className="su-music-filled" onClick={() => setShowPicker(true)}>
                    <div className="su-music-art">
                      {selectedMusic.album_image && (
                        <img src={selectedMusic.album_image} alt=""
                          style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
                      )}
                    </div>
                    <div className="su-music-meta">
                      <p className="su-music-name">{selectedMusic.name}</p>
                      <p className="su-music-artist">{selectedMusic.artist_name}</p>
                    </div>
                    <span className="su-music-clip">from {fmt(selectedMusic.startTime || 0)}</span>
                    <button
                      className="su-music-remove"
                      aria-label="Remove music"
                      onClick={e => { e.stopPropagation(); setSelectedMusic(null); }}
                    >
                      ✕
                    </button>
                  </div>
                ) : (
                  <button className="su-music-empty" onClick={() => setShowPicker(true)}>
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                      strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                      <path d="M9 18V5l12-2v13"/>
                      <circle cx="6" cy="18" r="3"/>
                      <circle cx="18" cy="16" r="3"/>
                    </svg>
                    Add music
                  </button>
                )}

                <p className="su-credit">
                  Previews via{' '}
                  <a href="https://music.apple.com" target="_blank" rel="noreferrer">Apple Music</a>
                  {selectedMusic?.geniusUrl && (
                    <> · Lyrics via{' '}
                      <a href="https://genius.com" target="_blank" rel="noreferrer">Genius</a>
                    </>
                  )}
                </p>
              </div>
            </div>
          )}

          {error && <p className="su-error">{error}</p>}
        </div>

        {/* Footer nav */}
        <div className={`su-footer${step === 2 ? ' su-footer--wide' : ''}`}>
          <button className="su-btn su-btn--ghost" onClick={goBack}
            disabled={step === 1 || uploading}
            style={{ visibility: step === 1 ? 'hidden' : 'visible' }}>
            Back
          </button>
          {step < STEPS.length ? (
            <button className="su-btn su-btn--primary" onClick={goNext} disabled={!canNext}>
              Next
            </button>
          ) : (
            <button className="su-btn su-btn--primary" onClick={handleSubmit}
              disabled={!file || uploading}>
              {uploading ? 'Sharing…' : 'Share to story'}
            </button>
          )}
        </div>
      </div>
    </>
  );
}