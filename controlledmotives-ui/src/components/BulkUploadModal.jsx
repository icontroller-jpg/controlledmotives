import { useState, useRef } from 'react';

/*
  Accepts two upload modes:
  1. Image files  — drag & drop or file picker (JPG/PNG/WEBP)
  2. JSON catalog — a brands/creators bulk catalog in this shape:
     [
       {
         "title": "Product Name",
         "artist": "Brand / Creator handle",
         "price": 120,
         "image_url": "https://...",
         "category": "Fashion",
         "description": "..."
       },
       ...
     ]
*/

export default function BulkUploadModal({ onClose, onUpload }) {
  const [tab, setTab]           = useState('images');  // 'images' | 'catalog'
  const [files, setFiles]       = useState([]);
  const [catalogText, setCatalogText] = useState('');
  const [dragging, setDragging] = useState(false);
  const [error, setError]       = useState('');
  const [processing, setProcessing] = useState(false);
  const fileRef = useRef();

  // ── Image drop ─────────────────────────────────────────────
  const handleDrop = e => {
    e.preventDefault();
    setDragging(false);
    const dropped = Array.from(e.dataTransfer.files).filter(f => f.type.startsWith('image/'));
    setFiles(prev => [...prev, ...dropped]);
  };

  const handleFileInput = e => {
    const picked = Array.from(e.target.files).filter(f => f.type.startsWith('image/'));
    setFiles(prev => [...prev, ...picked]);
  };

  const removeFile = idx => setFiles(prev => prev.filter((_, i) => i !== idx));

  // ── Submit images ──────────────────────────────────────────
  const submitImages = async () => {
    if (!files.length) return;
    setProcessing(true);

    const cards = await Promise.all(files.map((file, i) => new Promise(resolve => {
      const reader = new FileReader();
      reader.onload = e => resolve({
        id:        `upload_${Date.now()}_${i}`,
        title:     file.name.replace(/\.[^/.]+$/, '').replace(/[-_]/g, ' '),
        artist:    'You',
        image_url: e.target.result,
        source:    'upload',
        price:     null,
        date:      new Date().getFullYear().toString(),
      });
      reader.readAsDataURL(file);
    })));

    onUpload(cards);
  };

  // ── Submit JSON catalog ───────────────────────────────────
  const submitCatalog = () => {
    setError('');
    let parsed;
    try {
      parsed = JSON.parse(catalogText);
      if (!Array.isArray(parsed)) throw new Error('Root must be a JSON array');
    } catch (err) {
      setError(`Invalid JSON: ${err.message}`);
      return;
    }

    const cards = parsed.map((item, i) => ({
      id:        `upload_catalog_${Date.now()}_${i}`,
      title:     item.title     || 'Untitled',
      artist:    item.artist    || 'Unknown',
      image_url: item.image_url || '',
      price:     item.price     || null,
      category:  item.category  || 'Art',
      source:    'upload',
      date:      item.date      || '',
    })).filter(c => c.image_url);

    if (!cards.length) {
      setError('No valid items found. Make sure each item has an image_url.');
      return;
    }

    onUpload(cards);
  };

  return (
    <div className="modal-backdrop" onClick={e => e.target === e.currentTarget && onClose()}>
      <div className="modal">

        {/* Header */}
        <div className="modal__header">
          <div>
            <h2 className="modal__title">Bulk Upload</h2>
            <p className="modal__sub">Add your catalog to the gallery</p>
          </div>
          <button className="modal__close" onClick={onClose}>
            <svg viewBox="0 0 20 20" fill="none" width="18" height="18">
              <path d="M5 5l10 10M15 5L5 15" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round"/>
            </svg>
          </button>
        </div>

        {/* Tabs */}
        <div className="modal__tabs">
          <button className={`modal__tab ${tab === 'images' ? 'modal__tab--active' : ''}`} onClick={() => setTab('images')}>
            Image Files
          </button>
          <button className={`modal__tab ${tab === 'catalog' ? 'modal__tab--active' : ''}`} onClick={() => setTab('catalog')}>
            JSON Catalog
          </button>
        </div>

        {/* Images tab */}
        {tab === 'images' && (
          <div className="modal__body">
            <div
              className={`modal__dropzone ${dragging ? 'modal__dropzone--active' : ''}`}
              onDragOver={e => { e.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={handleDrop}
              onClick={() => fileRef.current.click()}
            >
              <svg viewBox="0 0 48 48" fill="none" width="40" height="40" className="modal__drop-icon">
                <path d="M24 8v24M12 20l12-12 12 12" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                <path d="M8 38h32" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
              </svg>
              <p className="modal__drop-text">Drop images here or <span>browse</span></p>
              <p className="modal__drop-hint">JPG, PNG, WEBP · Any size</p>
              <input ref={fileRef} type="file" multiple accept="image/*" style={{ display: 'none' }} onChange={handleFileInput} />
            </div>

            {files.length > 0 && (
              <div className="modal__file-list">
                {files.map((f, i) => (
                  <div key={i} className="modal__file-item">
                    <img src={URL.createObjectURL(f)} alt={f.name} className="modal__file-thumb" />
                    <span className="modal__file-name">{f.name}</span>
                    <button className="modal__file-remove" onClick={() => removeFile(i)}>✕</button>
                  </div>
                ))}
              </div>
            )}

            <button
              className="modal__submit"
              disabled={!files.length || processing}
              onClick={submitImages}
            >
              {processing ? 'Processing…' : `Upload ${files.length || ''} ${files.length === 1 ? 'image' : 'images'}`}
            </button>
          </div>
        )}

        {/* Catalog tab */}
        {tab === 'catalog' && (
          <div className="modal__body">
            <p className="modal__catalog-hint">
              Paste your JSON catalog below. Each item needs at minimum <code>title</code>, <code>artist</code>, and <code>image_url</code>.
            </p>

            <div className="modal__catalog-example">
              <p className="modal__example-label">Example shape:</p>
              <pre className="modal__example-code">{`[
  {
    "title": "Air Max 90",
    "artist": "Nike",
    "price": 120,
    "image_url": "https://...",
    "category": "Fashion"
  }
]`}</pre>
            </div>

            <textarea
              className="modal__catalog-input"
              placeholder='[{ "title": "...", "artist": "...", "image_url": "..." }]'
              value={catalogText}
              onChange={e => setCatalogText(e.target.value)}
              rows={10}
            />

            {error && <p className="modal__error">{error}</p>}

            <button
              className="modal__submit"
              disabled={!catalogText.trim()}
              onClick={submitCatalog}
            >
              Import Catalog
            </button>
          </div>
        )}
      </div>
    </div>
  );
}