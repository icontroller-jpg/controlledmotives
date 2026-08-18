import React from "react";

export default function AboutPage() {
  return (
    <div className="cm-page">
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,300..600;1,9..144,400..500&family=Archivo:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap');

        .cm-page {
          --bg: #15140F;
          --bg-2: #1C1B15;
          --parchment: #ECE6D6;
          --parchment-dim: #DCD4BE;
          --brass: #B0904F;
          --brass-dim: #8C7038;
          --oxblood: #6E2734;
          --ink: #1B1812;
          --bone: #EDE9DD;
          --bone-dim: #B6AE9C;

          background: var(--bg);
          color: var(--bone);
          font-family: 'Archivo', sans-serif;
          min-height: 100vh;
          line-height: 1.6;
        }

        .cm-page * { box-sizing: border-box; }

        .cm-page a { color: var(--brass); text-decoration: none; }
        .cm-page a:hover { text-decoration: underline; text-decoration-color: var(--brass-dim); }
        .cm-page a:focus-visible,
        .cm-page button:focus-visible {
          outline: 2px solid var(--brass);
          outline-offset: 3px;
        }

        .cm-wrap { max-width: 1080px; margin: 0 auto; padding: 0 28px; }

        /* ---------- Nav ---------- */
        .cm-nav {
          display: flex; align-items: center; justify-content: space-between;
          padding: 28px 0;
          border-bottom: 1px solid rgba(176,144,79,0.25);
        }
        .cm-mark {
          font-family: 'IBM Plex Mono', monospace;
          font-size: 13px;
          letter-spacing: 0.22em;
          color: var(--bone);
        }
        .cm-nav-links { display: flex; gap: 28px; font-size: 13px; letter-spacing: 0.04em; color: var(--bone-dim); }
        .cm-nav-links a { color: var(--bone-dim); }

        /* ---------- Hero ---------- */
        .cm-hero {
          display: grid;
          grid-template-columns: 1.1fr 0.9fr;
          gap: 64px;
          align-items: center;
          padding: 96px 0 80px;
        }
        .cm-eyebrow {
          font-family: 'IBM Plex Mono', monospace;
          font-size: 12px;
          letter-spacing: 0.18em;
          color: var(--brass);
          text-transform: uppercase;
          margin-bottom: 22px;
        }
        .cm-hero h1 {
          font-family: 'Fraunces', serif;
          font-weight: 400;
          font-size: clamp(36px, 5vw, 58px);
          line-height: 1.08;
          margin: 0 0 26px;
          color: var(--bone);
        }
        .cm-hero h1 em {
          font-style: italic;
          font-weight: 400;
          color: var(--brass);
        }
        .cm-hero p { font-size: 16px; color: var(--bone-dim); max-width: 460px; }

        .cm-frame {
          aspect-ratio: 4/5;
          border: 1px solid var(--brass);
          padding: 18px;
          position: relative;
        }
        .cm-frame-inner {
          width: 100%; height: 100%;
          background: linear-gradient(160deg, #2A2820 0%, #4A4636 38%, #6E2734 75%, #3A2522 100%);
          position: relative;
          overflow: hidden;
        }
        .cm-frame-inner::after {
          content: "";
          position: absolute; inset: 0;
          background: repeating-linear-gradient(115deg, rgba(255,255,255,0.025) 0 2px, transparent 2px 6px);
        }
        .cm-placard {
          position: absolute;
          left: 18px; bottom: -28px;
          background: var(--parchment);
          color: var(--ink);
          padding: 14px 18px;
          width: calc(100% - 36px);
          font-family: 'IBM Plex Mono', monospace;
          font-size: 11px;
          letter-spacing: 0.04em;
          display: flex;
          justify-content: space-between;
          box-shadow: 0 14px 30px rgba(0,0,0,0.35);
        }
        .cm-placard span:first-child { color: var(--oxblood); }

        /* ---------- Section heading ---------- */
        .cm-section { padding: 88px 0; border-top: 1px solid rgba(176,144,79,0.18); }
        .cm-section-head { display: flex; align-items: baseline; gap: 16px; margin-bottom: 46px; }
        .cm-section-head .num {
          font-family: 'IBM Plex Mono', monospace;
          font-size: 12px;
          color: var(--brass);
          letter-spacing: 0.1em;
        }
        .cm-section-head h2 {
          font-family: 'Fraunces', serif;
          font-weight: 400;
          font-size: 28px;
          margin: 0;
          color: var(--bone);
        }

        /* ---------- Pillars (unordered set, no numbering) ---------- */
        .cm-pillars {
          display: grid;
          grid-template-columns: repeat(3, 1fr);
          gap: 36px;
        }
        .cm-pillar { border-top: 1px solid var(--brass); padding-top: 18px; }
        .cm-pillar h3 {
          font-family: 'Fraunces', serif;
          font-weight: 500;
          font-size: 19px;
          margin: 0 0 10px;
          color: var(--bone);
        }
        .cm-pillar p { font-size: 14.5px; color: var(--bone-dim); margin: 0; }

        /* ---------- How it works (true sequence — roman numerals) ---------- */
        .cm-steps { display: grid; gap: 30px; }
        .cm-step { display: grid; grid-template-columns: 64px 1fr; gap: 24px; align-items: start; }
        .cm-step .roman {
          font-family: 'Fraunces', serif;
          font-style: italic;
          font-size: 30px;
          color: var(--brass-dim);
        }
        .cm-step h3 { font-family: 'Fraunces', serif; font-weight: 500; font-size: 18px; margin: 0 0 6px; color: var(--bone); }
        .cm-step p { font-size: 14.5px; color: var(--bone-dim); margin: 0; max-width: 520px; }

        /* ---------- Founder note ---------- */
        .cm-quote {
          background: var(--bg-2);
          border-left: 2px solid var(--oxblood);
          padding: 36px 40px;
          max-width: 680px;
        }
        .cm-quote p {
          font-family: 'Fraunces', serif;
          font-style: italic;
          font-size: 21px;
          line-height: 1.5;
          color: var(--bone);
          margin: 0 0 18px;
        }
        .cm-quote cite {
          font-family: 'IBM Plex Mono', monospace;
          font-size: 12px;
          letter-spacing: 0.06em;
          color: var(--bone-dim);
          font-style: normal;
        }

        /* ---------- Trust strip ---------- */
        .cm-trust { display: grid; grid-template-columns: repeat(2, 1fr); gap: 28px; }
        .cm-trust-item { font-size: 14px; color: var(--bone-dim); padding-left: 18px; border-left: 1px solid var(--parchment-dim); }
        .cm-trust-item strong { color: var(--bone); display: block; font-size: 14.5px; margin-bottom: 4px; font-weight: 600; }

        /* ---------- CTA ---------- */
        .cm-cta {
          text-align: center;
          padding: 100px 0;
        }
        .cm-cta h2 {
          font-family: 'Fraunces', serif;
          font-weight: 400;
          font-size: clamp(28px, 4vw, 40px);
          color: var(--bone);
          margin: 0 0 30px;
        }
        .cm-btn {
          display: inline-block;
          font-family: 'IBM Plex Mono', monospace;
          font-size: 12.5px;
          letter-spacing: 0.12em;
          text-transform: uppercase;
          color: var(--bone);
          border: 1px solid var(--brass);
          padding: 16px 34px;
          background: transparent;
          cursor: pointer;
          transition: background 0.2s ease, color 0.2s ease;
        }
        .cm-btn:hover { background: var(--brass); color: var(--ink); text-decoration: none; }
        @media (prefers-reduced-motion: reduce) { .cm-btn { transition: none; } }

        /* ---------- Footer ---------- */
        .rs-footer {
          font-size: 12px;
          color: var(--bone-dim);
          text-align: center;
          line-height: 1.7;
          padding: 40px 0 56px;
          border-top: 1px solid rgba(176,144,79,0.18);
        }
        .rs-footer a { color: var(--bone-dim); }
        .rs-footer a:hover { color: var(--brass); }

        @media (max-width: 760px) {
          .cm-hero { grid-template-columns: 1fr; padding-top: 56px; }
          .cm-pillars { grid-template-columns: 1fr; }
          .cm-trust { grid-template-columns: 1fr; }
          .cm-nav-links { gap: 16px; }
        }
      `}</style>

      <div className="cm-wrap">
        <nav className="cm-nav">
          <span className="cm-mark">CONTROLLED MOTIVES</span>
          <div className="cm-nav-links">
            <a href="/about">About</a>
            <a href="/help">Help</a>
            <a href="/privacy">Privacy</a>
            <a href="/terms">Terms</a>
          </div>
        </nav>

        <section className="cm-hero">
          <div>
            <div className="cm-eyebrow">Est. 2026</div>
            <h1>Every acquisition begins<br /> with <em>intention</em>.</h1>
            <p>
              Controlled Motives is a private marketplace for art collected on
              purpose — work issued as authenticated NFTs, settled in real
              currency, held by people who buy because they mean to, not
              because the timer is running out.
            </p>
          </div>
          <div className="cm-frame">
            <div className="cm-frame-inner" />
            <div className="cm-placard">
              <span>No. 001</span>
              <span>Curated Acquisition</span>
              <span>Est. 2026</span>
            </div>
          </div>
        </section>

        <section className="cm-section">
          <div className="cm-section-head">
            <h2>What we are</h2>
          </div>
          <div className="cm-pillars">
            <div className="cm-pillar">
              <h3>Curated, not crawled</h3>
              <p>Every artist and work on Controlled Motives passes through a standing review committee. We turn down far more than we list.</p>
            </div>
            <div className="cm-pillar">
              <h3>Provenance, verified</h3>
              <p>Ownership and edition history are recorded on-chain and paired with a written certificate, so a piece's story travels with it.</p>
            </div>
            <div className="cm-pillar">
              <h3>Settled, not staked</h3>
              <p>Your balance lives against a linked bank account. Buy or sell and the money moves the same day — no wallet gymnastics required. A flat 1.9% platform fee applies on completed transactions, nothing hidden in the spread.</p>
            </div>
          </div>
        </section>

        <section className="cm-section">
          <div className="cm-section-head">
            <span className="num">I–III</span>
            <h2>How it works</h2>
          </div>
          <div className="cm-steps">
            <div className="cm-step">
              <span className="roman">I.</span>
              <div>
                <h3>Discover</h3>
                <p>Browse a rotating collection introduced in small, deliberate drops rather than an infinite feed.</p>
              </div>
            </div>
            <div className="cm-step">
              <span className="roman">II.</span>
              <div>
                <h3>Acquire</h3>
                <p>Pay from your linked bank balance. The work is reserved the instant your offer clears — no gas fees to estimate, no wallet pop-ups.</p>
              </div>
            </div>
            <div className="cm-step">
              <span className="roman">III.</span>
              <div>
                <h3>Hold</h3>
                <p>Your certificate and on-chain record sit in your collection page. Resell whenever you choose, on your terms.</p>
              </div>
            </div>
          </div>
        </section>

        <section className="cm-section">
          <div className="cm-section-head">
            <h2>From the founder</h2>
          </div>
          <div className="cm-quote">
            <p>
              "We didn't build this for people flipping jpegs before breakfast.
              We built it for the collector who sees a piece, sits with it for
              a week, and then buys it because they still can't stop thinking
              about it."
            </p>
            <cite>— Walter Nyika, Founder, Controlled Motives</cite>
          </div>
        </section>

        <section className="cm-section">
          <div className="cm-section-head">
            <h2>Built to be trusted</h2>
          </div>
          <div className="cm-trust">
            <div className="cm-trust-item">
              <strong>Bank-grade custody</strong>
              Your fiat balance is held with a licensed banking partner, never commingled with company funds.
            </div>
            <div className="cm-trust-item">
              <strong>On-chain provenance</strong>
              Ownership history is public, permanent, and independently verifiable — by you or anyone else.
            </div>
            <div className="cm-trust-item">
              <strong>Identity-verified collectors</strong>
              Every account is verified before its first transaction, which keeps the floor honest for everyone.
            </div>
            <div className="cm-trust-item">
              <strong>Human review</strong>
              A standing committee reviews every artist before they're invited to list — collection size is a choice, not an accident.
            </div>
          </div>
        </section>

        <section className="cm-cta">
          <h2>Request an invitation.</h2>
          <a className="cm-btn" href="/login">Request Access</a>
        </section>

        <p className="rs-footer">
          <a href="/about">About</a> · <a href="/help">Help</a> · <a href="/privacy">Privacy</a> · <a href="/terms">Terms</a>
          <br />
          © 2026 Controlled Motives
        </p>
      </div>
    </div>
  );
}