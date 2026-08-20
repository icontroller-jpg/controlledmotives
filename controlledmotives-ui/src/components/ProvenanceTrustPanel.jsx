import { useEffect, useState } from 'react';
import './ProvenanceTrustPanel.css';

/**
 * Collector-facing trust/provenance section for the artwork detail
 * page (spec item 10). Fetches GET /api/artworks/<id>/provenance/ and
 * renders the "CONTROLLED MOTIVES VERIFIED" block. Never collapses
 * AI-generated / AI-assisted / AI-enhanced-display / normal-processing
 * into a single flag -- each is shown as its own row (spec item 16).
 *
 * Drop this into the artwork detail page:
 *   <ProvenanceTrustPanel artworkId={artwork.id} api={api} />
 */
export default function ProvenanceTrustPanel({ artworkId, api }) {
  const [data, setData] = useState(null);
  const [showHistory, setShowHistory] = useState(false);
  const [history, setHistory] = useState(null);

  useEffect(() => {
    if (!artworkId) return;
    api.getArtworkProvenance(artworkId).then(setData).catch(() => setData(null));
  }, [artworkId, api]);

  if (!data) return null;
  const t = data.trust_summary;

  const loadHistory = async () => {
    if (history) { setShowHistory(s => !s); return; }
    const events = await api.getArtworkProvenanceHistory(artworkId);
    setHistory(events);
    setShowHistory(true);
  };

  return (
    <div className="ptp-panel">
      <p className="ptp-eyebrow">Controlled Motives Verified</p>

      <div className="ptp-row">
        <span className="ptp-label">Creator</span>
        <span className="ptp-value">{t.creator}</span>
      </div>
      <div className="ptp-row">
        <span className="ptp-label">Creation</span>
        <span className="ptp-value">{t.creation_label}</span>
      </div>
      <div className="ptp-row">
        <span className="ptp-label">AI involvement</span>
        <span className="ptp-value">{t.ai_involvement_label}</span>
      </div>
      {t.ai_tools_declared && (
        <div className="ptp-row">
          <span className="ptp-label">AI tool disclosed</span>
          <span className="ptp-value">{t.ai_tools_declared}</span>
        </div>
      )}
      <div className="ptp-row">
        <span className="ptp-label">Original</span>
        <span className="ptp-value">{t.original_preserved ? 'Preserved' : 'Not yet processed'}</span>
      </div>
      <div className="ptp-row">
        <span className="ptp-label">Display image</span>
        <span className="ptp-value">{t.display_image_enhanced ? 'Platform-enhanced' : 'Unmodified'}</span>
      </div>
      <div className="ptp-row">
        <span className="ptp-label">Provenance</span>
        <span className="ptp-value">{t.provenance_status_label}</span>
      </div>

      <button type="button" className="ptp-history-btn" onClick={loadHistory}>
        {showHistory ? 'Hide artwork history' : 'View artwork history →'}
      </button>

      {showHistory && history && (
        <ul className="ptp-history-list">
          {history.map(ev => (
            <li key={ev.id}>
              <span className="ptp-history-type">{ev.event_type.replace(/_/g, ' ')}</span>
              <span className="ptp-history-date">{new Date(ev.created_at).toLocaleDateString()}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
