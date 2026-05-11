/**
 * BuyArtwork.jsx
 * --------------
 * Hybrid purchase flow:
 *   1. Try internal balance first  → instant settlement, no MoonPay
 *   2. If insufficient funds       → offer MoonPay top-up, then auto-retry
 *
 * Props:
 *   post       — Post object (needs: id, min_price_eth, price, is_for_sale)
 *   asset      — asset to pay with, default "ETH"
 *   onSuccess  — callback(updatedPost) after confirmed purchase
 */

import { useState, useEffect, useRef } from 'react'
import { api } from '../api'

const POLL_INTERVAL_MS = 3000

export default function BuyArtwork({ post, asset = 'ETH', onSuccess }) {
  const [step, setStep]   = useState('idle')   // idle | buying | topup | polling | done | error
  const [error, setError] = useState('')
  const pollTimer         = useRef(null)
  const popupRef          = useRef(null)

  useEffect(() => () => clearInterval(pollTimer.current), [])

  // ─────────────────────────────────────────────────────────────────────── //
  //  Step 1: try internal settlement
  // ─────────────────────────────────────────────────────────────────────── //

  const handleBuy = async () => {
    setStep('buying')
    setError('')

    try {
      const result = await api.buyArtwork({ artwork_id: post.id, asset })

      if (result.success) {
        setStep('done')
        onSuccess?.({ ...post, is_for_sale: false, mint_status: 'minted' })
        return
      }
    } catch (err) {
      const data = err?.response?.data ?? {}

      // ── Insufficient balance → offer top-up ───────────────────────── //
      if (data.requires_topup) {
        setStep('topup')
        return
      }

      setStep('error')
      setError(data.error || err.message || 'Something went wrong.')
    }
  }

  // ─────────────────────────────────────────────────────────────────────── //
  //  Step 2 (optional): MoonPay top-up, then poll balance + retry
  // ─────────────────────────────────────────────────────────────────────── //

  const handleTopup = async () => {
    setStep('polling')
    setError('')

    try {
      // Open MoonPay so the user can deposit funds
      const { url } = await api.getMoonPayUrl({
        wallet_address:  'PLATFORM_WALLET',
        currency_amount: post.min_price_eth || post.price || '0.01',
        post_id:         post.id,
      })

      popupRef.current = window.open(url, 'moonpay', 'width=500,height=700,left=200,top=100')

      // Poll every 3 s; once balance is sufficient, retry settlement automatically
      pollTimer.current = setInterval(async () => {
        try {
          // Re-attempt the internal buy — backend will reject again if still short
          const result = await api.buyArtwork({ artwork_id: post.id, asset })

          if (result.success) {
            clearInterval(pollTimer.current)
            popupRef.current?.close()
            setStep('done')
            onSuccess?.({ ...post, is_for_sale: false, mint_status: 'minted' })
            return
          }
        } catch (err) {
          const data = err?.response?.data ?? {}

          // Still not enough funds — keep polling
          if (data.requires_topup) return

          // Something else went wrong — surface the error
          clearInterval(pollTimer.current)
          popupRef.current?.close()
          setStep('error')
          setError(data.error || 'Settlement failed after top-up.')
        }

        // User closed MoonPay popup without completing payment
        if (popupRef.current?.closed) {
          clearInterval(pollTimer.current)
          setStep('topup')   // let them try again
        }
      }, POLL_INTERVAL_MS)

    } catch (err) {
      setStep('error')
      setError(err.message || 'Could not open payment window.')
    }
  }

  // ─────────────────────────────────────────────────────────────────────── //
  //  Render
  // ─────────────────────────────────────────────────────────────────────── //

  if (step === 'done') return (
    <div className="buy-done">
      <span className="buy-done-mark">✦</span>
      <p className="buy-done-title">You own this piece.</p>
      <p className="buy-done-sub">A receipt has been sent to your email.</p>
    </div>
  )

  return (
    <div className="buy-artwork">

      {/* ── Initial buy button ── */}
      {step === 'idle' && (
        <button className="buy-btn" onClick={handleBuy}>
          <span className="buy-btn-icon">◈</span>
          Buy now
        </button>
      )}

      {/* ── Processing internal settlement ── */}
      {step === 'buying' && (
        <div className="buy-status">
          <span className="buy-pulse" />
          <div className="buy-status-text">
            <p className="buy-status-title">Processing…</p>
            <p className="buy-status-sub">Settling from your balance.</p>
          </div>
        </div>
      )}

      {/* ── Insufficient balance: offer top-up ── */}
      {step === 'topup' && (
        <div className="buy-topup">
          <p className="buy-topup-title">Insufficient balance</p>
          <p className="buy-topup-sub">
            Your {asset} balance is too low. Top up with a card via MoonPay,
            then the purchase will complete automatically.
          </p>
          <button className="buy-btn" onClick={handleTopup}>
            <span className="buy-btn-icon">◈</span>
            Top up &amp; buy
          </button>
          <button
            className="buy-cancel"
            onClick={() => { setStep('idle'); setError('') }}
          >
            Cancel
          </button>
        </div>
      )}

      {/* ── Waiting for MoonPay deposit + auto-retry ── */}
      {step === 'polling' && (
        <div className="buy-status">
          <span className="buy-pulse" />
          <div className="buy-status-text">
            <p className="buy-status-title">Waiting for deposit</p>
            <p className="buy-status-sub">
              Complete payment in the MoonPay window. Purchase will
              confirm automatically once funds arrive.
            </p>
          </div>
        </div>
      )}

      {/* ── Error state ── */}
      {step === 'error' && (
        <div className="buy-error">
          <p className="buy-error-msg">{error}</p>
          <button
            className="buy-retry"
            onClick={() => { setStep('idle'); setError('') }}
          >
            Try again
          </button>
        </div>
      )}

    </div>
  )
}