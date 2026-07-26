import { useState, useEffect, useRef } from 'react'
import { api } from '../api'

export default function BuyArtwork({ post, onSuccess }) {
  const [step, setStep]   = useState('idle')
  const [error, setError] = useState('')
  const pollTimer         = useRef(null)
  const popupRef          = useRef(null)

  useEffect(() => () => clearInterval(pollTimer.current), [])

  const handleBuy = async () => {
    setStep('moonpay')
    setError('')

    try {
      const { url } = await api.getMoonPayUrl({
        wallet_address:  'PLATFORM_WALLET',
        currency_amount: post.price || '0.01',
        post_id:         post.id,
      })

      popupRef.current = window.open(url, 'moonpay', 'width=500,height=700,left=200,top=100')

      // Poll the post every 3s — only the webhook can flip mint_status to "minted"
      pollTimer.current = setInterval(async () => {
        try {
          const updated = await api.getPost(post.id)

          // ✅ Payment confirmed by webhook
          if (updated.mint_status === 'minted' && !updated.is_for_sale) {
            clearInterval(pollTimer.current)
            popupRef.current?.close()
            setStep('done')
            onSuccess?.(updated)
            return
          }

          // ✅ Payment failed/cancelled by webhook — re-enable buy button
          if (updated.mint_status === 'failed' || updated.mint_status === 'cancelled') {
            clearInterval(pollTimer.current)
            popupRef.current?.close()
            setStep('error')
            setError('Payment was not completed. Please try again.')
            return
          }

          // User closed popup but webhook hasn't fired yet — just reset UI
          if (popupRef.current?.closed && updated.is_for_sale) {
            clearInterval(pollTimer.current)
            setStep('idle')
          }

        } catch {
          // network blip — keep polling
        }
      }, 3000)

    } catch (err) {
      setStep('error')
      setError(err.message || 'Something went wrong.')
    }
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
          Own This Masterpiece
        </button>
      )}

      {step === 'moonpay' && (
        <div className="buy-status">
          <span className="buy-pulse" />
          <div className="buy-status-text">
            <p className="buy-status-title">Complete payment</p>
            <p className="buy-status-sub">Finish in the MoonPay window, then return here.</p>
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