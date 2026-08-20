import './CreationDisclosure.css';

const OPTIONS = [
  { value: 'artist_created',             label: 'Created entirely by me' },
  { value: 'artist_created_ai_assisted', label: 'Created by me with AI assistance' },
  { value: 'ai_generated',               label: 'Generated primarily using AI' },
  { value: 'unknown',                    label: "I'm not sure / I don't know" },
];

/**
 * Artist-facing "How was this artwork created?" disclosure (spec item 9).
 * Controlled component -- the parent (UploadPage) owns the value and
 * sends it back as creation_method / ai_involvement / ai_tools_declared
 * in the upload FormData. See UploadPage.integration.md for wiring.
 */
export default function CreationDisclosure({ value, onChange }) {
  const showAiFields = value.creation_method === 'artist_created_ai_assisted'
    || value.creation_method === 'ai_generated';

  const set = (patch) => onChange({ ...value, ...patch });

  return (
    <div className="cd-wrap">
      <p className="up-lbl">How was this artwork created? <span className="up-req">*</span></p>

      <div className="cd-options">
        {OPTIONS.map(opt => (
          <label key={opt.value} className={`cd-option ${value.creation_method === opt.value ? 'is-active' : ''}`}>
            <input
              type="radio"
              name="creation_method"
              value={opt.value}
              checked={value.creation_method === opt.value}
              onChange={() => set({ creation_method: opt.value })}
            />
            <span>{opt.label}</span>
          </label>
        ))}
      </div>

      {showAiFields && (
        <div className="cd-ai-fields">
          <p className="up-lbl">AI tool / model used (optional)</p>
          <input
            className="up-inp"
            type="text"
            value={value.ai_tools_declared}
            onChange={e => set({ ai_tools_declared: e.target.value })}
            placeholder="e.g. Midjourney, Photoshop Generative Fill"
            maxLength={255}
          />
          <p className="up-lbl" style={{ marginTop: 10 }}>Nature / extent of AI involvement (optional)</p>
          <textarea
            className="up-inp up-textarea"
            rows={2}
            value={value.ai_involvement}
            onChange={e => set({ ai_involvement: e.target.value })}
            placeholder="e.g. AI generated the background; composition and figures are hand-painted."
            maxLength={2000}
          />
        </div>
      )}

      <p className="cd-hint">
        This helps collectors understand how your work was made. It's disclosed transparently
        on the artwork page — it's never used to reject or penalize a listing.
      </p>
    </div>
  );
}
