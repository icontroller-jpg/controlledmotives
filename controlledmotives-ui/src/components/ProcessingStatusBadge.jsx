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
 * Pass the same `api` object UploadPage already uses (see
 * api.patch.md for the new methods it needs).
 */
export default function ProcessingStatusBadge({ artworkId, api, intervalMs = 3000 }) {
  const [status, setStatus] = useState('pending');
  const [error, setError] = useState(null);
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
      } catch {
        // Transient network errors shouldn't stop polling.
      }
    };

    poll();
    timerRef.current = setInterval(poll, intervalMs);
    return () => { cancelled = true; clearInterval(timerRef.current); };
  }, [artworkId, api, intervalMs]);

  return (
    <div className={`psb-badge psb-${status}`}>
      <span className="psb-dot" />
      <span>{LABELS[status] || status}</span>
      {status === 'failed' && error && <span className="psb-error"> — {error}</span>}
    </div>
  );
}
