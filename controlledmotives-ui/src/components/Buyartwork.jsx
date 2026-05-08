import { useState } from 'react'
import { api } from '../api'

export default function BuyArtwork({ post, onSuccess }) {
  const [step, setStep]     = useState('idle')
  const [error, setError]   = useState('')
  const [txHash, setTxHash] = useState('')

  const handleBuy = async () => {
    setStep('moonpay')
    setError('')

    try {
      const { url } = await api.getMoonPayUrl({
        wallet_address:  'PLATFORM_WALLET',
        currency_amount: post.price || '0.01',
        post_id:         post.id,
      })

      const popup = window.open(url, 'moonpay', 'width=500,height=700,left=200,top=100')

      const pollTimer = setInterval(async () => {
        if (popup?.closed) {
          clearInterval(pollTimer)
          try {
            await api.confirmPurchase({
              post_id:          post.id,
              transaction_hash: null,
              token_id:         null,
              buyer_wallet:     null,
            })
            setStep('done')
            onSuccess?.({})
          } catch {
            setStep('error')
            setError('Purchase could not be confirmed. Please contact support.')
          }
        }
      }, 1000)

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
      {txHash && (

          className="buy-etherscan"
          href={`https://sepolia.etherscan.io/tx/${txHash}`}
          target="_blank"
          rel="noreferrer"
        >
          View on Etherscan ↗
        </a>
      )}
    </div>
  )

  return (
    <div className="buy-artwork">

      {step === 'idle' && (
        <button className="buy-btn" onClick={handleBuy}>
          <span className="buy-btn-icon">◈</span>
          Buy with card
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