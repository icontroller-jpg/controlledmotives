import { useEffect, useRef, useState } from 'react';
import './ProcessingStatusBadge.css';

const LABELS = {
  pending: 'Queued',
  processing: 'Processing image…',
  completed: 'Processing complete',
  failed: 'Processing failed',
};

/**
 * Polls GET /api/artworks/<id>/provenance/status/ every `intervalMs`
 * until the pipeline reaches a terminal state (completed/failed).
 * Once completed, also fetches /provenance/quality/ — if the image was
 * flagged (needs_enhancement), shows a "Reprocess" button that calls
 * POST /api/artworks/<id>/reprocess-quality/, then resumes polling.
 * Pass the same `api` object UploadPage already uses.
 */
export default function ProcessingStatusBadge({ artworkId, api, intervalMs = 3000 }) {
  const [status, setStatus] = useState('pending');
  const [error, setError] = useState(null);
  const [quality, setQuality] = useState(null);
  const [reprocessing, setReprocessing] = useState(false);
  const [reprocessError, setReprocessError] = useState(null);
  const timerRef = useRef();

  useEffect(() => {
    if (!artworkId) return;
    let cancelled = false;

    const poll = async () => {
      try {
        const res = await api.getArtworkProvenanceStatus(artworkId);
        if (cancelled) return;
        setStatus(res.processing_status);
        setError(res.processing_error);
        if (res.processing_status === 'completed' || res.processing_status === 'failed') {
          clearInterval(timerRef.current);
        }
        if (res.processing_status === 'completed') {
          try {
            const q = await api.getArtworkProvenanceQuality(artworkId);
            if (!cancelled) setQuality(q);
          } catch {
            // Non-fatal — badge still shows the processing result without
            // the quality flag if this call fails.
          }
        }
      } catch {
        // Transient network errors shouldn't stop polling.
      }
    };

    poll();
    timerRef.current = setInterval(poll, intervalMs);
    return () => { cancelled = true; clearInterval(timerRef.current); };
  }, [artworkId, api, intervalMs]);

  const handleReprocess = async () => {
    setReprocessing(true);
    setReprocessError(null);
    try {
      await api.reprocessQuality(artworkId);
      // Re-enter the polling loop from 'processing' so the badge reflects
      // the fresh run instead of the stale completed/quality state.
      setStatus('processing');
      setQuality(null);
      const res = await api.getArtworkProvenanceStatus(artworkId);
      setStatus(res.processing_status);
      setError(res.processing_error);
      if (res.processing_status === 'completed') {
        const q = await api.getArtworkProvenanceQuality(artworkId);
        setQuality(q);
      } else if (res.processing_status !== 'failed') {
        timerRef.current = setInterval(async () => {
          const r = await api.getArtworkProvenanceStatus(artworkId);
          setStatus(r.processing_status);
          setError(r.processing_error);
          if (r.processing_status === 'completed' || r.processing_status === 'failed') {
            clearInterval(timerRef.current);
            if (r.processing_status === 'completed') {
              const q = await api.getArtworkProvenanceQuality(artworkId);
              setQuality(q);
            }
          }
        }, intervalMs);
      }
    } catch (err) {
      setReprocessError(err.message || 'Could not reprocess this image.');
    } finally {
      setReprocessing(false);
    }
  };

  const showReprocessButton = status === 'completed' && quality?.needs_enhancement;

  return (
    <div className={`psb-badge psb-${status}`}>
      <span className="psb-dot" />
      <span>{LABELS[status] || status}</span>
      {status === 'failed' && error && <span className="psb-error"> — {error}</span>}

      {showReprocessButton && (
        <div className="psb-quality-flag">
          <span className="psb-quality-note">Image quality could be improved</span>
          <button
            type="button"
            className="psb-reprocess-btn"
            onClick={handleReprocess}
            disabled={reprocessing}
          >
            {reprocessing ? 'Reprocessing…' : 'Reprocess'}
          </button>
          {reprocessError && <span className="psb-error"> — {reprocessError}</span>}
        </div>
      )}
    </div>
  );
}