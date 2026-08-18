
import React, { useState } from "react";

const CATEGORIES = [
  {
    id: "start",
    label: "Getting Started",
    items: [
      {
        q: "How do I open an account?",
        a: "Sign up with your email, verify your identity (we ask for a government ID and a quick selfie match), then link a bank account. Most people are fully verified in under ten minutes.",
      },
      {
        q: "Why do you need my ID?",
        a: "We're a regulated financial service as well as a marketplace. Identity verification is required before anyone can move money or hold a balance, and it keeps the collector base genuine.",
      },
      {
        q: "Is there a membership fee?",
        a: "No. Browsing and account setup are free. We only take a fee when a sale completes — see Payments & Balance below.",
      },
    ],
  },
  {
    id: "buying",
    label: "Buying & Collecting",
    items: [
      {
        q: "How do I buy a piece?",
        a: "Open the listing and select Acquire. The amount is drawn from your Controlled Motives balance, and the NFT plus its certificate appear in your collection immediately.",
      },
      {
        q: "What am I actually receiving?",
        a: "An authenticated NFT recording your ownership, plus a written certificate of provenance. Some works also include a license to display the associated image; check each listing's terms, since copyright isn't transferred by default.",
      },
      {
        q: "Can I resell what I buy?",
        a: "Yes, at any time, at any price you set. We charge a resale fee identical to the original sale fee — see Payments & Balance.",
      },
    ],
  },
  {
    id: "selling",
    label: "Selling & Consigning",
    items: [
      {
        q: "How do artists get listed?",
        a: "Through our review committee. Apply from your profile under Sell, and include a portfolio. We respond to every application, usually within two weeks.",
      },
      {
        q: "When do I get paid for a sale?",
        a: "The moment a buyer's payment clears, your share lands in your balance. From there, a bank transfer to your linked account typically takes one to three business days.",
      },
      {
        q: "Do you take a commission?",
        a: "Yes — see the fee breakdown under Payments & Balance. There are no listing fees, only a percentage on completed sales.",
      },
    ],
  },
  {
    id: "payments",
    label: "Payments & Balance",
    items: [
      {
        q: "How does my balance work?",
        a: "It works like a linked cash balance, similar to apps you may already use. Add funds from your bank, spend them on acquisitions, and withdraw your balance back to your bank whenever you like.",
      },
      {
        q: "How long do withdrawals take?",
        a: "Standard withdrawals arrive in one to three business days. An instant withdrawal option is available to eligible debit cards for a small fee.",
      },
      {
        q: "What fees should I expect?",
        a: "Buyers pay no fee beyond the listed price. Sellers pay a commission on each completed sale, shown clearly before you confirm a listing. Instant withdrawals carry a separate, disclosed fee.",
      },
      {
        q: "Is my balance insured?",
        a: "Funds are held with our licensed banking partner and are eligible for standard deposit insurance up to the applicable limit, the same as a regular bank balance.",
      },
    ],
  },
  {
    id: "authenticity",
    label: "Authenticity & Provenance",
    items: [
      {
        q: "How is a piece verified before listing?",
        a: "Our committee confirms the artist's identity and the work's originality before minting. Each NFT is then issued on-chain, with the minting transaction visible to anyone.",
      },
      {
        q: "What happens if a dispute comes up over a piece's origin?",
        a: "Open a case from the listing page. Our provenance team investigates against the original minting record and the artist's verified account before any resolution.",
      },
    ],
  },
  {
    id: "security",
    label: "Account & Security",
    items: [
      {
        q: "How do I turn on extra account security?",
        a: "Go to Settings → Security and enable two-step verification. We strongly recommend it for any account holding a balance.",
      },
      {
        q: "I think someone accessed my account without permission.",
        a: "Change your password immediately, then contact support from the link below. We can freeze your balance and review recent activity while we sort it out.",
      },
    ],
  },
];

export default function HelpPage() {
  const [openCategory, setOpenCategory] = useState(CATEGORIES[0].id);
  const [openItem, setOpenItem] = useState(null);

  return (
    <div className="cm-page">
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,300..600;1,9..144,400..500&family=Archivo:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap');

        .cm-page {
          --bg: #15140F; --bg-2: #1C1B15;
          --parchment: #ECE6D6; --parchment-dim: #DCD4BE;
          --brass: #B0904F; --brass-dim: #8C7038;
          --oxblood: #6E2734; --ink: #1B1812;
          --bone: #EDE9DD; --bone-dim: #B6AE9C;
          background: var(--bg); color: var(--bone);
          font-family: 'Archivo', sans-serif;
          min-height: 100vh; line-height: 1.6;
        }
        .cm-page * { box-sizing: border-box; }
        .cm-page a { color: var(--brass); text-decoration: none; }
        .cm-page a:hover { text-decoration: underline; }
        .cm-page button:focus-visible, .cm-page a:focus-visible {
          outline: 2px solid var(--brass); outline-offset: 3px;
        }
        .cm-wrap { max-width: 1080px; margin: 0 auto; padding: 0 28px; }

        .cm-nav { display: flex; align-items: center; justify-content: space-between; padding: 28px 0; border-bottom: 1px solid rgba(176,144,79,0.25); }
        .cm-mark { font-family: 'IBM Plex Mono', monospace; font-size: 13px; letter-spacing: 0.22em; }
        .cm-nav-links { display: flex; gap: 28px; font-size: 13px; color: var(--bone-dim); }
        .cm-nav-links a { color: var(--bone-dim); }

        .cm-help-hero { padding: 76px 0 48px; }
        .cm-eyebrow { font-family: 'IBM Plex Mono', monospace; font-size: 12px; letter-spacing: 0.18em; color: var(--brass); text-transform: uppercase; margin-bottom: 18px; }
        .cm-help-hero h1 { font-family: 'Fraunces', serif; font-weight: 400; font-size: clamp(32px, 4.5vw, 48px); margin: 0 0 16px; }
        .cm-help-hero p { color: var(--bone-dim); max-width: 520px; font-size: 15.5px; }

        .cm-help-body { display: grid; grid-template-columns: 230px 1fr; gap: 48px; padding-bottom: 100px; }

        .cm-cat-list { position: sticky; top: 28px; align-self: start; display: flex; flex-direction: column; gap: 2px; }
        .cm-cat-btn {
          text-align: left; background: none; border: none; cursor: pointer;
          font-family: 'Archivo', sans-serif; font-size: 14px; color: var(--bone-dim);
          padding: 11px 14px; border-left: 2px solid transparent;
        }
        .cm-cat-btn.active { color: var(--bone); border-left-color: var(--brass); background: var(--bg-2); }
        .cm-cat-btn:hover { color: var(--bone); }

        .cm-faq-section h2 {
          font-family: 'Fraunces', serif; font-weight: 400; font-size: 24px;
          margin: 0 0 28px; padding-bottom: 14px; border-bottom: 1px solid rgba(176,144,79,0.25);
        }
        .cm-faq-item { border-bottom: 1px solid rgba(176,144,79,0.15); }
        .cm-faq-q {
          width: 100%; display: flex; justify-content: space-between; align-items: center; gap: 16px;
          background: none; border: none; text-align: left; cursor: pointer;
          padding: 20px 0; color: var(--bone); font-family: 'Archivo', sans-serif; font-size: 15.5px; font-weight: 500;
        }
        .cm-faq-q .sign { font-family: 'IBM Plex Mono', monospace; color: var(--brass); font-size: 16px; flex-shrink: 0; }
        .cm-faq-a { color: var(--bone-dim); font-size: 14.5px; padding: 0 0 22px; max-width: 580px; }

        .cm-contact-strip {
          margin-top: 30px; padding: 22px 24px; background: var(--bg-2);
          border-left: 2px solid var(--oxblood); font-size: 14px; color: var(--bone-dim);
        }
        .cm-contact-strip a { color: var(--brass); }

        .rs-footer { font-size: 12px; color: var(--bone-dim); text-align: center; line-height: 1.7; padding: 40px 0 56px; border-top: 1px solid rgba(176,144,79,0.18); }
        .rs-footer a { color: var(--bone-dim); }
        .rs-footer a:hover { color: var(--brass); }

        @media (max-width: 760px) {
          .cm-help-body { grid-template-columns: 1fr; }
          .cm-cat-list { position: static; flex-direction: row; overflow-x: auto; gap: 6px; padding-bottom: 8px; }
          .cm-cat-btn { border-left: none; border-bottom: 2px solid transparent; white-space: nowrap; }
          .cm-cat-btn.active { border-left: none; border-bottom-color: var(--brass); }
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

        <section className="cm-help-hero">
          <div className="cm-eyebrow">Help Center</div>
          <h1>Answers, before you have to ask.</h1>
          <p>Everything about acquiring, selling, and moving money on Controlled Motives. Can't find it here — reach a person at the bottom of the page.</p>
        </section>

        <div className="cm-help-body">
          <div className="cm-cat-list">
            {CATEGORIES.map((cat) => (
              <button
                key={cat.id}
                className={"cm-cat-btn" + (openCategory === cat.id ? " active" : "")}
                onClick={() => { setOpenCategory(cat.id); setOpenItem(null); }}
              >
                {cat.label}
              </button>
            ))}
          </div>

          <div className="cm-faq-section">
            {CATEGORIES.filter((c) => c.id === openCategory).map((cat) => (
              <div key={cat.id}>
                <h2>{cat.label}</h2>
                {cat.items.map((item, idx) => {
                  const key = cat.id + idx;
                  const isOpen = openItem === key;
                  return (
                    <div className="cm-faq-item" key={key}>
                      <button
                        className="cm-faq-q"
                        onClick={() => setOpenItem(isOpen ? null : key)}
                        aria-expanded={isOpen}
                      >
                        {item.q}
                        <span className="sign">{isOpen ? "–" : "+"}</span>
                      </button>
                      {isOpen && <div className="cm-faq-a">{item.a}</div>}
                    </div>
                  );
                })}
              </div>
            ))}

            <div className="cm-contact-strip">
              Still stuck? Email <a href="mailto:notifications@controlledmotives.com">notifications@controlledmotives.com</a> — verified collectors typically hear back within one business day.
            </div>
          </div>
        </div>

        <p className="rs-footer">
          <a href="/about">About</a> · <a href="/help">Help</a> · <a href="/privacy">Privacy</a> · <a href="/terms">Terms</a>
          <br />
          © 2026 Controlled Motives
        </p>
      </div>
    </div>
  );
}