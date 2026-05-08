import { useState } from 'react'
import { ethers } from 'ethers'
import { api } from '../api'

const CONTRACT_ADDRESS = import.meta.env.VITE_NFT_CONTRACT_ADDRESS

const REDEEM_ABI = [
  {
    inputs: [
      {
        components: [
          { internalType: 'address', name: 'artist',    type: 'address' },
          { internalType: 'string',  name: 'tokenURI',  type: 'string'  },
          { internalType: 'uint256', name: 'minPrice',  type: 'uint256' },
          { internalType: 'uint256', name: 'nonce',     type: 'uint256' },
          { internalType: 'bytes',   name: 'signature', type: 'bytes'   },
        ],
        internalType: 'tuple',
        name: 'voucher',
        type: 'tuple',
      },
    ],
    name: 'redeemVoucher',
    outputs: [{ internalType: 'uint256', name: '', type: 'uint256' }],
    stateMutability: 'payable',
    type: 'function',
  },
]

export default function BuyArtwork({ post, onSuccess }) {
  const [step, setStep]       = useState('idle')
  const [error, setError]     = useState('')
  const [txHash, setTxHash]   = useState('')
  const [tokenId, setTokenId] = useState('')

const handleBuy = async () => {
      setStep('moonpay')
      setError('')

      try {
        if (!window.ethereum) throw new Error('MetaMask not found. Please install MetaMask.')

        const provider        = new ethers.BrowserProvider(window.ethereum)
        await provider.send('eth_requestAccounts', [])
        const signer          = await provider.getSigner()
        const collectorWallet = await signer.getAddress()

        const amount = post.min_price_eth
          ? ethers.formatEther(post.min_price_eth)
          : post.price || '0.01'

        const { url } = await api.getMoonPayUrl({
          wallet_address:  collectorWallet,
          currency_amount: amount,
          post_id:         post.id,
        })

        const popup = window.open(url, 'moonpay', 'width=500,height=700,left=200,top=100')

        const pollTimer = setInterval(async () => {
          if (popup?.closed) {
            clearInterval(pollTimer)
            if (post.voucher_signature) {
              await redeemVoucher(signer, collectorWallet)
            } else {
              await api.confirmPurchase({
                post_id:          post.id,
                transaction_hash: null,
                token_id:         null,
                buyer_wallet:     collectorWallet,
              })
              setStep('done')
              onSuccess?.({})
            }
          }
        }, 1000)

      } catch (err) {
        setStep('error')
        setError(err.message || 'Something went wrong.')
      }
    }
  const redeemVoucher = async (signer, collectorWallet) => {
    setStep('redeeming')
    try {
      const contract = new ethers.Contract(CONTRACT_ADDRESS, REDEEM_ABI, signer)

      const voucher = {
        artist:    post.blockchain_address,
        tokenURI:  post.token_uri,
        minPrice:  post.min_price_eth,
        nonce:     post.voucher_nonce,
        signature: post.voucher_signature,
      }

      const tx      = await contract.redeemVoucher(voucher, { value: post.min_price_eth })
      setTxHash(tx.hash)
      const receipt = await tx.wait()

      const newTokenId = receipt.logs?.[0]?.topics?.[3]
        ? parseInt(receipt.logs[0].topics[3], 16).toString()
        : null
      setTokenId(newTokenId)

      await api.confirmPurchase({
        post_id:          post.id,
        transaction_hash: tx.hash,
        token_id:         newTokenId,
        buyer_wallet:     collectorWallet,
      })

      setStep('done')
      onSuccess?.({ txHash: tx.hash, tokenId: newTokenId })

    } catch (err) {
      setStep('error')
      setError(
        err.message?.includes('user rejected')
          ? 'Transaction cancelled.'
          : err.message || 'Transaction failed.'
      )
    }
  }

  /* ── Done ── */
  if (step === 'done') return (
    <div className="buy-done">
      <span className="buy-done-mark">✦</span>
      <p className="buy-done-title">You own this piece.</p>
      <p className="buy-done-sub">NFT minted to your wallet.</p>
      {txHash && (
        <a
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

      {/* ── Idle ── */}
      {step === 'idle' && (
        <button className="buy-btn" onClick={handleBuy}>
          <span className="buy-btn-icon">◈</span>
          Buy with card or crypto
        </button>
      )}

      {/* ── MoonPay open ── */}
      {step === 'moonpay' && (
        <div className="buy-status">
          <span className="buy-pulse" />
          <div className="buy-status-text">
            <p className="buy-status-title">Complete payment</p>
            <p className="buy-status-sub">Finish in the MoonPay window, then return here.</p>
          </div>
        </div>
      )}

      {/* ── Redeeming ── */}
      {step === 'redeeming' && (
        <div className="buy-status">
          <span className="buy-pulse" />
          <div className="buy-status-text">
            <p className="buy-status-title">Minting your NFT…</p>
            {txHash
              ? <p className="buy-status-sub">TX: {txHash.slice(0, 10)}…{txHash.slice(-6)}</p>
              : <p className="buy-status-sub">Waiting for confirmation.</p>
            }
          </div>
        </div>
      )}

      {/* ── Error ── */}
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