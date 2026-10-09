import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'

const RAZORPAY_SCRIPT_URL = 'https://checkout.razorpay.com/v1/checkout.js'
let razorpayScriptPromise = null

function loadRazorpayScript() {
  if (window.Razorpay) return Promise.resolve(true)
  if (razorpayScriptPromise) return razorpayScriptPromise

  razorpayScriptPromise = new Promise((resolve) => {
    const script = document.createElement('script')
    script.src = RAZORPAY_SCRIPT_URL
    script.onload = () => resolve(true)
    script.onerror = () => resolve(false)
    document.body.appendChild(script)
  })

  return razorpayScriptPromise
}

// CHANGED — the root cause of "only working for post not artworks":
// item_id was always `post.id`, regardless of contentType. Post and
// Artwork have separate id sequences (post.artwork_id != post.id), so
// contentType="artwork" was silently sending the Post's id to a lookup
// that queries the Artwork table, which either 404s or — worse — could
// coincidentally match a different, unrelated artwork with the same id.
//
// Since Post.artwork is the pointer set up in the Artwork/Edition
// redesign, this now resolves the correct id itself instead of trusting
// the caller to pass the right one:
//   - contentType="post"    → use post.id (unchanged, this path worked)
//   - contentType="artwork" → prefer post.artwork.id (nested artwork on
//     a Post object) if present, else fall back to post.id (covers the
//     case where the caller already passes an Artwork object directly)
function resolveItemId(post, contentType) {
  if (contentType === 'artwork') {
    return post?.artwork?.id ?? post?.id;
  }
  return post?.id;
}

// NEW — props:
//   skipProvenance: false (default) → clicking "Own" first opens the
//     provenance page (/own/:type/:id), which shows why the piece is worth
//     owning. That page renders this same component with skipProvenance
//     set, so its button goes straight to payment.
//   label: text on the idle button ("Own" by default; the provenance page
//     uses "Proceed to own").
export default function BuyArtwork({
  post,
  contentType = 'post',
  onSuccess,
  skipProvenance = false,
  label = 'Own',
}) {
  const [step, setStep]   = useState('idle') // idle | loading | checkout | verifying | done | error
  const [error, setError] = useState('')
  const navigate = useNavigate()

  const handleBuy = async () => {
    if (!skipProvenance) {
      const provenanceId = resolveItemId(post, contentType)
      if (provenanceId) {
        const path = `/own/${contentType}/${provenanceId}`
        try {
          // Carry the artwork along so the page opens instantly and
          // survives a refresh (router state lives in history).
          navigate(path, { state: { artwork: post } })
        } catch {
          navigate(path)
        }
        return
      }
    }

    setStep('loading')
    setError('')

    const itemId = resolveItemId(post, contentType);
    if (!itemId) {
      setStep('error');
      setError(
        contentType === 'artwork'
          ? 'This post has no linked artwork to purchase.'
          : 'Nothing to purchase — missing item id.'
      );
      return;
    }

    const scriptLoaded = await loadRazorpayScript()
    if (!scriptLoaded) {
      setStep('error')
      setError('Could not load the payment widget. Check your connection and try again.')
      return
    }

    let order
    try {
      order = await api.createRazorpayOrder({
        content_type: contentType,
        item_id: itemId,
      })
    } catch (err) {
      setStep('error')
      setError(err.message || 'Something went wrong creating the order.')
      return
    }

    setStep('checkout')

    const rzp = new window.Razorpay({
      key:         order.key,
      order_id:    order.order_id,
      amount:      order.amount,
      currency:    order.currency,
      name:        order.name,
      description: order.description,
      theme: { color: '#7F77DD' },

      handler: async (response) => {
        setStep('verifying')
        try {
          const updated = await api.verifyRazorpayPayment({
            razorpay_order_id:   response.razorpay_order_id,
            razorpay_payment_id: response.razorpay_payment_id,
            razorpay_signature:  response.razorpay_signature,
          })
          setStep('done')
          onSuccess?.(updated)
        } catch (err) {
          setStep('error')
          setError(err.message || 'Payment verification failed. Contact support if you were charged.')
        }
      },

      modal: {
        ondismiss: () => {
          setStep((current) => (current === 'checkout' ? 'idle' : current))
        },
      },
    })

    rzp.on('payment.failed', () => {
      setStep('error')
      setError('Payment failed. Please try again.')
    })

    rzp.open()
  }

  if (step === 'done') return (
    <div className="buy-done">
      <span className="buy-done-mark">✦</span>
      <p className="buy-done-title">You own this piece.</p>
      <p className="buy-done-sub">A receipt has been sent to your email.</p>
    </div>
  )

  return (
    <div className="buy-artwork">

      {step === 'idle' && (
        <button className="buy-btn" onClick={handleBuy}>
          <span className="buy-btn-icon">◈</span>
          {label}
        </button>
      )}

      {(step === 'loading' || step === 'checkout') && (
        <div className="buy-status">
          <span className="buy-pulse" />
          <div className="buy-status-text">
            <p className="buy-status-title">
              {step === 'loading' ? 'Preparing payment…' : 'Complete payment'}
            </p>
            <p className="buy-status-sub">
              {step === 'loading'
                ? 'Setting things up.'
                : 'Choose UPI, card, netbanking or wallet in the Razorpay window.'}
            </p>
          </div>
        </div>
      )}

      {step === 'verifying' && (
        <div className="buy-status">
          <span className="buy-pulse" />
          <div className="buy-status-text">
            <p className="buy-status-title">Confirming payment…</p>
            <p className="buy-status-sub">Almost there.</p>
          </div>
        </div>
      )}

      {step === 'error' && (
        <div className="buy-error">
          <p className="buy-error-msg">{error}</p>
          <button className="buy-retry" onClick={() => { setStep('idle'); setError('') }}>
            Try again
          </button>
        </div>
      )}

    </div>
  )
}