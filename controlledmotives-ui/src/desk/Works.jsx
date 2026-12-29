import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';

import { desk, saveBlob } from './api';
import { ErrorNote, Field, SecureImage, useAction, useLoad } from './ui';

const thumb = (id) => () => desk(`images/${id}/?size=thumb`, { blob: true });

export function WorkList() {
  const { data, error, loading } = useLoad(() => desk('works/'), []);
  const [q, setQ] = useState('');
  const shown = (data || []).filter((w) => `${w.artist_name} ${w.title} ${w.medium}`.toLowerCase().includes(q.toLowerCase()));
  return (
    <section>
      <header className="page-head">
        <div><p className="eyebrow">Visible only to you</p><h1>Works</h1></div>
        <div className="actions"><Link className="btn quiet" to="/desk/browse">Browse platform collection</Link><Link className="btn" to="/desk/works/new">Add a work</Link></div>
      </header>
      <ErrorNote>{error}</ErrorNote>
      {loading && <p className="muted">Loading your inventory…</p>}
      {data && data.length > 5 && (
        <input className="search" aria-label="Search works" placeholder="Search artist, title or medium" value={q} onChange={(e) => setQ(e.target.value)} />
      )}
      {data && data.length === 0 && <div className="empty"><p>No works yet. Record one, add images, then issue a tear sheet or open a room. No inventory of your own? <Link to="/desk/browse">Browse the platform collection</Link> and add works to show your clients.</p></div>}
      {data && data.length > 0 && shown.length === 0 && <p className="muted">Nothing matches “{q}”.</p>}
      <div className="cards">
        {shown.map((w) => (
          <Link key={w.id} to={`/desk/works/${w.id}`} className="card">
            {w.images[0]
              ? <div className="frame"><SecureImage id={w.images[0].id} load={thumb(w.images[0].id)} alt="" /></div>
              : <div className="frame empty-frame">No image</div>}
            <strong>{w.artist_name}</strong>
            <em>{w.title}{w.year ? `, ${w.year}` : ''}</em>
            <small className={w.readiness.missing.length ? 'warn' : 'ok'}>
              {w.readiness.missing.length ? `Dossier needs: ${w.readiness.missing.join(', ').toLowerCase()}` : 'Dossier complete'}
            </small>
          </Link>
        ))}
      </div>
    </section>
  );
}

const BLANK = {
  artist_name: '', title: '', year: '', medium: '', dimensions: '', edition: '', signature: '', description: '',
  provenance: [], exhibitions: [], literature: '', condition_summary: '', condition_date: '', condition_by: '',
  price_amount: '', price_currency: 'USD', internal_notes: '',
};

function toPayload(form) {
  const nul = (v) => (v === '' || v === undefined ? null : v);
  const { id, images, readiness, unaccounted, archived, created_at, updated_at, ...rest } = form;
  return {
    ...rest,
    year: nul(rest.year),
    price_amount: nul(rest.price_amount),
    condition_date: nul(rest.condition_date),
    provenance: rest.provenance.filter((p) => p.holder.trim())
      .map((p) => ({ ...p, from_year: nul(p.from_year), to_year: nul(p.to_year), note: p.note || '' })),
    exhibitions: rest.exhibitions.filter((x) => x.venue.trim())
      .map((x) => ({ ...x, year: nul(x.year), title: x.title || '' })),
  };
}

function Repeater({ rows, onChange, columns, blank, addLabel }) {
  return (
    <div className="repeater">
      {rows.map((row, i) => (
        <div className="repeat-row" key={i}>
          {columns.map((c) => (
            <input key={c.key} className={c.className} type={c.type || 'text'} placeholder={c.label} aria-label={`${c.label}, entry ${i + 1}`}
              value={row[c.key] ?? ''} onChange={(e) => onChange(rows.map((r, n) => (n === i ? { ...r, [c.key]: e.target.value } : r)))} />
          ))}
          <button type="button" className="linkish" onClick={() => onChange(rows.filter((_, n) => n !== i))}>Remove</button>
        </div>
      ))}
      <button type="button" className="btn quiet" onClick={() => onChange([...rows, { ...blank }])}>{addLabel}</button>
    </div>
  );
}

function DossierPanel({ work, dirty }) {
  const [preparedFor, setPreparedFor] = useState('');
  const [priceMode, setPriceMode] = useState('hidden');
  const { busy, error, run } = useAction();
  return (
    <aside className="panel">
      <h2>Tear sheet &amp; dossier</h2>
      {work.readiness.missing.length > 0 && <p className="warn">Still missing: {work.readiness.missing.join(', ').toLowerCase()}. You can generate it now; those sections will be left out.</p>}
      <Field label="Prepared for" hint="Printed on every page and watermarked across images.">
        <input value={preparedFor} maxLength={80} onChange={(e) => setPreparedFor(e.target.value)} />
      </Field>
      <Field label="Price on the document">
        <select value={priceMode} onChange={(e) => setPriceMode(e.target.value)}>
          <option value="hidden">Leave price off</option>
          <option value="on_request">“Price on request”</option>
          <option value="shown" disabled={!work.price_amount}>Show my recorded price</option>
        </select>
      </Field>
      <button type="button" className="btn" disabled={busy || dirty || !preparedFor.trim()} onClick={() => run(async () => {
        const blob = await desk(`works/${work.id}/dossier/`, { method: 'POST', body: { prepared_for: preparedFor, price_mode: priceMode }, blob: true });
        saveBlob(blob, `${work.artist_name} - ${work.title}.pdf`);
      })}>{busy ? 'Composing PDF…' : 'Download PDF'}</button>
      {dirty && <p className="muted">Save your changes first.</p>}
      <ErrorNote>{error}</ErrorNote>
    </aside>
  );
}

export function WorkEditor() {
  const { id } = useParams();
  const isNew = id === 'new';
  const navigate = useNavigate();
  const [form, setForm] = useState(isNew ? BLANK : null);
  const [saved, setSaved] = useState(null);
  const [dirty, setDirty] = useState(false);
  const { busy, error, run } = useAction();
  const upload = useAction();

  useEffect(() => {
    setDirty(false);
    if (isNew) { setForm(BLANK); setSaved(null); return; }
    if (saved?.id === id) return;
    setForm(null);
    run(async () => {
      const w = await desk(`works/${id}/`);
      setSaved(w); setForm(clean(w));
    });
  }, [id]);

  useEffect(() => {
    if (!dirty) return undefined;
    const warn = (e) => { e.preventDefault(); e.returnValue = ''; };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [dirty]);

  if (!form) return <><ErrorNote>{error}</ErrorNote>{!error && <p className="muted">Opening the record…</p>}</>;

  const change = (patch) => { setForm({ ...form, ...patch }); setDirty(true); };
  const bind = (k) => ({ value: form[k] ?? '', onChange: (e) => change({ [k]: e.target.value }) });

  const save = (e) => {
    e.preventDefault();
    run(async () => {
      const w = await desk(isNew ? 'works/' : `works/${id}/`, { method: isNew ? 'POST' : 'PATCH', body: toPayload(form) });
      setSaved(w); setForm(clean(w)); setDirty(false);
      if (isNew) navigate(`/desk/works/${w.id}`, { replace: true });
    });
  };

  const addImages = (files) => upload.run(async () => {
    for (const file of files) {
      const data = new FormData();
      data.append('image', file);
      // eslint-disable-next-line no-await-in-loop
      setSaved(await desk(`works/${saved.id}/images/`, { method: 'POST', body: data }));
    }
  });

  return (
    <section>
      <header className="page-head">
        <div><p className="eyebrow"><Link to="/desk/works">Works</Link></p><h1>{isNew ? 'Record a work' : saved?.title}</h1></div>
      </header>
      <div className="split">
        <form onSubmit={save}>
          <fieldset className="grid"><legend>The work</legend>
            <Field label="Artist"><input required {...bind('artist_name')} /></Field>
            <Field label="Title"><input required {...bind('title')} /></Field>
            <Field label="Year"><input type="number" min="1000" max="2100" {...bind('year')} /></Field>
            <Field label="Medium"><input {...bind('medium')} /></Field>
            <Field label="Dimensions"><input {...bind('dimensions')} placeholder="120 × 90 cm" /></Field>
            <Field label="Edition"><input {...bind('edition')} /></Field>
            <Field label="Signature and inscriptions" wide><input {...bind('signature')} /></Field>
            <Field label="Description" wide><textarea rows={4} {...bind('description')} /></Field>
          </fieldset>

          <fieldset><legend>Provenance</legend>
            <p className="muted">Clients see these entries as written. Describe confidential owners accordingly, for example “Private collection, Switzerland”.</p>
            <Repeater rows={form.provenance} addLabel="Add an owner" blank={{ from_year: '', to_year: '', holder: '', note: '' }}
              onChange={(provenance) => change({ provenance })}
              columns={[{ key: 'from_year', label: 'From', type: 'number', className: 'yr' }, { key: 'to_year', label: 'To', type: 'number', className: 'yr' },
                { key: 'holder', label: 'Owner or collection' }, { key: 'note', label: 'How acquired' }]} />
            {!dirty && saved?.unaccounted.length > 0 && (
              <div className="notice">
                <strong>Only you see this.</strong> No owner is recorded for: {saved.unaccounted.map((g) => `${g.from_year}–${g.to_year}`).join(', ')}.
                This reads your dates only. It is not a title, stolen-art or sanctions check.
              </div>
            )}
          </fieldset>

          <fieldset><legend>Exhibitions and literature</legend>
            <Repeater rows={form.exhibitions} addLabel="Add an exhibition" blank={{ year: '', title: '', venue: '' }}
              onChange={(exhibitions) => change({ exhibitions })}
              columns={[{ key: 'year', label: 'Year', type: 'number', className: 'yr' }, { key: 'title', label: 'Exhibition title' }, { key: 'venue', label: 'Venue' }]} />
            <Field label="Literature" wide><textarea rows={3} {...bind('literature')} /></Field>
          </fieldset>

          <fieldset className="grid"><legend>Condition</legend>
            <Field label="Summary" wide><textarea rows={3} {...bind('condition_summary')} /></Field>
            <Field label="Examined by"><input {...bind('condition_by')} /></Field>
            <Field label="Date of examination"><input type="date" {...bind('condition_date')} /></Field>
          </fieldset>

          <fieldset className="grid"><legend>Private to your desk</legend>
            <Field label="Your recorded price" hint="Never shown unless you choose to, room by room."><input type="number" min="0" step="0.01" {...bind('price_amount')} /></Field>
            <Field label="Currency"><input maxLength={3} {...bind('price_currency')} /></Field>
            <Field label="Internal notes" hint="Never sent to clients." wide><textarea rows={3} {...bind('internal_notes')} /></Field>
          </fieldset>

          <div className="savebar">
            <button className="btn" disabled={busy}>{busy ? 'Saving…' : 'Save record'}</button>
            <span className="muted" role="status">{dirty ? 'Unsaved changes' : saved ? 'Saved' : ''}</span>
            {!isNew && <button type="button" className="linkish danger" onClick={() => {
              if (window.confirm('Remove this work from your inventory? Rooms that already include it keep showing it until they close or you revoke them.')) {
                run(async () => { await desk(`works/${saved.id}/`, { method: 'DELETE' }); navigate('/desk/works'); });
              }
            }}>Archive work</button>}
            <ErrorNote>{error}</ErrorNote>
          </div>
        </form>

        <div className="side">
          <aside className="panel">
            <h2>Images</h2>
            {!saved && <p className="muted">Save the record, then add images.</p>}
            {saved && <>
              <div className="thumbs">
                {saved.images.map((i) => (
                  <figure key={i.id}>
                    <SecureImage id={i.id} load={thumb(i.id)} alt="" />
                    <button type="button" className="linkish" onClick={() => {
                      if (window.confirm('Delete this image?')) {
                        upload.run(async () => {
                          await desk(`images/${i.id}/`, { method: 'DELETE' });
                          setSaved(await desk(`works/${saved.id}/`));
                        });
                      }
                    }}>Delete</button>
                  </figure>
                ))}
              </div>
              <label className="btn quiet file">{upload.busy ? 'Uploading…' : 'Add images'}
                <input type="file" accept="image/jpeg,image/png,image/webp,image/tiff" multiple disabled={upload.busy}
                  onChange={(e) => { addImages([...e.target.files]); e.target.value = ''; }} />
              </label>
              <p className="muted">Location and camera data are removed on upload. The first image leads.</p>
              <ErrorNote>{upload.error}</ErrorNote>
            </>}
          </aside>
          {saved && <DossierPanel work={saved} dirty={dirty} />}
        </div>
      </div>
    </section>
  );
}

function clean(w) {
  const out = { ...w };
  Object.keys(BLANK).forEach((k) => { if (out[k] === null) out[k] = ''; });
  return out;
}