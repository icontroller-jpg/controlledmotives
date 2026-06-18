import React, { useState } from "react";

const SECTIONS = [
  {
    id: "accept",
    title: "Acceptance of Terms",
    body: [
      "By creating an account or using Controlled Motives, you agree to these Terms. If you don't agree, don't use the service.",
    ],
  },
  {
    id: "eligibility",
    title: "Eligibility",
    body: [
      "You must be at least 18 years old, able to form a binding contract, and located somewhere we're permitted to operate. We may decline or close accounts in jurisdictions where our service isn't licensed to operate.",
    ],
  },
  {
    id: "account",
    title: "Account & Verification",
    body: [
      "You must provide accurate registration information and complete identity verification before holding a balance or transacting.",
      "You're responsible for activity under your account and for keeping your credentials secure.",
      "We may suspend or close an account that fails verification, shows signs of fraud, or violates these Terms.",
    ],
  },
  {
    id: "service",
    title: "Nature of the Service",
    body: [
      "Controlled Motives operates a marketplace connecting artists and collectors. We are not the artist, issuer, or guarantor of any work listed.",
      "Purchasing an NFT transfers the token and its associated ownership record, but does not transfer copyright in the underlying artwork unless a listing explicitly says otherwise.",
    ],
  },
  {
    id: "balance",
    title: "Linked Bank Account & Balance",
    body: [
      "Your Controlled Motives balance is funded from a bank account you link and is held by [Partner Bank Name], our licensed banking partner, on a pass-through basis.",
      "Withdrawals to your linked bank account are typically processed within one to three business days; expedited withdrawal options may carry a separate fee.",
      "We may delay or decline a transaction to comply with fraud-prevention or legal obligations.",
    ],
  },
  {
    id: "fees",
    title: "Fees",
    body: [
      "Sellers pay a commission on each completed sale, disclosed before a listing goes live. Buyers pay the listed price with no additional marketplace fee. Expedited withdrawals carry a disclosed flat or percentage fee.",
    ],
  },
  {
    id: "risk",
    title: "NFT & Market Risk",
    body: [
      "The value of art and NFTs can rise or fall, and past sales aren't a guarantee of future value.",
      "Blockchain transactions are generally irreversible. Once a transfer is confirmed on-chain, Controlled Motives cannot reverse it.",
      "We are not responsible for losses caused by blockchain network outages, third-party wallet issues, or market volatility.",
    ],
  },
  {
    id: "conduct",
    title: "Prohibited Conduct",
    body: [
      "Listing counterfeit, stolen, or infringing work.",
      "Using the service for money laundering or to evade sanctions.",
      "Manipulating prices through wash trading or coordinated bidding.",
      "Attempting to bypass identity verification.",
    ],
  },
  {
    id: "ip",
    title: "Intellectual Property",
    body: [
      "Artists retain copyright in their work except where a listing states otherwise. The Controlled Motives name, marks, and site design belong to us and may not be used without permission.",
    ],
  },
  {
    id: "disclaimer",
    title: "Disclaimers & Limitation of Liability",
    body: [
      "The service is provided as available, without warranties of any kind, to the fullest extent the law allows.",
      "To the fullest extent the law allows, Controlled Motives is not liable for indirect or consequential damages, or for losses tied to blockchain risk or market value changes.",
    ],
  },
  {
    id: "termination",
    title: "Termination",
    body: [
      "You may close your account at any time once your balance is withdrawn. We may suspend or terminate accounts that violate these Terms or applicable law.",
    ],
  },
  {
    id: "disputes",
    title: "Governing Law & Disputes",
    body: [
      "These Terms are governed by the laws of [insert jurisdiction], without regard to conflict-of-law rules. Disputes will be resolved as described in [insert arbitration/venue clause].",
    ],
  },
  {
    id: "changes",
    title: "Changes to these Terms",
    body: [
      "We may update these Terms from time to time. Continued use after an update means you accept the revised Terms, which we'll post here with a new effective date.",
    ],
  },
  {
    id: "contact",
    title: "Contact",
    body: [
      "Questions about these Terms can be sent to legal@controlledmotives.com.",
    ],
  },
];

export default function TermsPage() {
  const [active, setActive] = useState(SECTIONS[0].id);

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
        .cm-page button:focus-visible, .cm-page a:focus-visible { outline: 2px solid var(--brass); outline-offset: 3px; }
        .cm-wrap { max-width: 1080px; margin: 0 auto; padding: 0 28px; }

        .cm-nav { display: flex; align-items: center; justify-content: space-between; padding: 28px 0; border-bottom: 1px solid rgba(176,144,79,0.25); }
        .cm-mark { font-family: 'IBM Plex Mono', monospace; font-size: 13px; letter-spacing: 0.22em; }
        .cm-nav-links { display: flex; gap: 28px; font-size: 13px; color: var(--bone-dim); }
        .cm-nav-links a { color: var(--bone-dim); }

        .cm-legal-hero { padding: 70px 0 8px; }
        .cm-eyebrow { font-family: 'IBM Plex Mono', monospace; font-size: 12px; letter-spacing: 0.18em; color: var(--brass); text-transform: uppercase; margin-bottom: 18px; }
        .cm-legal-hero h1 { font-family: 'Fraunces', serif; font-weight: 400; font-size: clamp(30px, 4.5vw, 44px); margin: 0 0 10px; }
        .cm-legal-hero .effective { font-family: 'IBM Plex Mono', monospace; font-size: 12.5px; color: var(--bone-dim); }

        .cm-draft-note {
          margin: 36px 0 0; padding: 18px 22px; background: var(--parchment); color: var(--ink);
          border-left: 3px solid var(--oxblood); font-size: 13.5px; line-height: 1.55;
        }
        .cm-draft-note strong { color: var(--oxblood); }

        .cm-legal-body { display: grid; grid-template-columns: 250px 1fr; gap: 48px; padding: 48px 0 100px; }
        .cm-toc { position: sticky; top: 28px; align-self: start; display: flex; flex-direction: column; gap: 1px; }
        .cm-toc button {
          text-align: left; background: none; border: none; cursor: pointer;
          font-size: 13.5px; color: var(--bone-dim); padding: 9px 12px; border-left: 2px solid transparent;
          font-family: 'Archivo', sans-serif;
        }
        .cm-toc button .tag { font-family: 'IBM Plex Mono', monospace; color: var(--brass); margin-right: 8px; font-size: 12px; }
        .cm-toc button.active { color: var(--bone); border-left-color: var(--brass); background: var(--bg-2); }
        .cm-toc button:hover { color: var(--bone); }

        .cm-clause { padding-bottom: 44px; margin-bottom: 44px; border-bottom: 1px solid rgba(176,144,79,0.15); }
        .cm-clause:last-child { border-bottom: none; }
        .cm-clause-head { display: flex; gap: 14px; align-items: baseline; margin-bottom: 16px; }
        .cm-clause-head .tag { font-family: 'IBM Plex Mono', monospace; color: var(--brass); font-size: 13px; }
        .cm-clause-head h2 { font-family: 'Fraunces', serif; font-weight: 400; font-size: 21px; margin: 0; }
        .cm-clause ul { margin: 0; padding-left: 20px; color: var(--bone-dim); font-size: 14.5px; }
        .cm-clause ul li { margin-bottom: 10px; }
        .cm-clause p { color: var(--bone-dim); font-size: 14.5px; margin: 0; }

        .rs-footer { font-size: 12px; color: var(--bone-dim); text-align: center; line-height: 1.7; padding: 40px 0 56px; border-top: 1px solid rgba(176,144,79,0.18); }
        .rs-footer a { color: var(--bone-dim); }
        .rs-footer a:hover { color: var(--brass); }

        @media (max-width: 760px) {
          .cm-legal-body { grid-template-columns: 1fr; }
          .cm-toc { position: static; flex-direction: row; flex-wrap: wrap; }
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

        <section className="cm-legal-hero">
          <div className="cm-eyebrow">Legal</div>
          <h1>Terms of Service</h1>
          <div className="effective">Effective date: [insert date]</div>
          <div className="cm-draft-note">
            <strong>Draft template — not yet legal-reviewed.</strong> Because Controlled Motives transmits money and sells NFTs, these Terms should be reviewed by a licensed attorney covering money-transmitter licensing and securities-law exposure before publishing. Bracketed items — the banking partner's name, governing jurisdiction, and dispute-resolution clause — need to be filled in.
          </div>
        </section>

        <div className="cm-legal-body">
          <div className="cm-toc">
            {SECTIONS.map((s, i) => (
              <button
                key={s.id}
                className={"cm-toc-btn" + (active === s.id ? " active" : "")}
                onClick={() => setActive(s.id)}
              >
                <span className="tag">§{i + 1}</span>{s.title}
              </button>
            ))}
          </div>

          <div>
            {SECTIONS.map((s, i) => (
              <div className="cm-clause" key={s.id} id={s.id}>
                <div className="cm-clause-head">
                  <span className="tag">§{i + 1}</span>
                  <h2>{s.title}</h2>
                </div>
                {s.body.length > 1 ? (
                  <ul>{s.body.map((line, idx) => <li key={idx}>{line}</li>)}</ul>
                ) : (
                  <p>{s.body[0]}</p>
                )}
              </div>
            ))}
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