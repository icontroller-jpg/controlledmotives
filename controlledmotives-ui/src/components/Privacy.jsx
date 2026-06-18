import React, { useState } from "react";

const SECTIONS = [
  {
    id: "scope",
    title: "Scope of this Policy",
    body: [
      "This Policy explains what Controlled Motives collects, why, and how it's handled across our marketplace and linked-account payment service. It applies to anyone who creates an account, browses listings, or links a bank account.",
    ],
  },
  {
    id: "collect",
    title: "Information We Collect",
    body: [
      "Account information: name, email, and password when you register.",
      "Identity verification data: government ID, date of birth, and a selfie or biometric match, collected through our verification partner before your account can hold a balance or transact.",
      "Payment and banking information: linked bank account and routing details, processed by our banking partner. We do not store your full account number ourselves.",
      "Transaction data: purchases, sales, withdrawals, deposits, and balances.",
      "Blockchain data: the wallet address associated with your account and any NFTs minted or transferred to it. This data is recorded on a public ledger and is visible outside Controlled Motives.",
      "Device and usage data: IP address, browser type, and pages viewed, collected automatically.",
    ],
  },
  {
    id: "use",
    title: "How We Use Information",
    body: [
      "To create and secure your account, verify your identity, and meet legal recordkeeping requirements.",
      "To process purchases, sales, deposits, and withdrawals through our banking partner.",
      "To detect fraud and unauthorized account access.",
      "To communicate service updates, and, where you've opted in, marketing about new collections.",
      "To improve the marketplace based on aggregated usage patterns.",
    ],
  },
  {
    id: "share",
    title: "How We Share Information",
    body: [
      "Banking and payment partners, to move funds in and out of your balance.",
      "Identity verification vendors, to confirm who you are before your first transaction.",
      "The blockchain network itself, which is public by design — wallet addresses and transfer history are visible to anyone, not only Controlled Motives.",
      "Service providers who support hosting, analytics, and customer support under confidentiality obligations.",
      "Regulators or law enforcement, where required by a valid legal request.",
      "We do not sell your personal information to advertisers.",
    ],
  },
  {
    id: "retention",
    title: "Data Retention",
    body: [
      "We keep identity-verification and transaction records for as long as financial regulations require, which is typically several years after an account closes. Other account data is kept while your account is active and deleted within a reasonable period after closure, except where law requires longer retention.",
    ],
  },
  {
    id: "rights",
    title: "Your Rights & Choices",
    body: [
      "You can request a copy of the personal information we hold about you, ask us to correct it, or ask us to delete it.",
      "Deletion requests may be limited where we're required to retain financial or identity records under applicable law.",
      "You can opt out of marketing email at any time using the unsubscribe link, without affecting service messages about your account or transactions.",
    ],
  },
  {
    id: "cookies",
    title: "Cookies & Tracking",
    body: [
      "We use cookies to keep you signed in, remember preferences, and understand how the marketplace is used. You can control cookies through your browser settings; disabling some may affect site functionality.",
    ],
  },
  {
    id: "security",
    title: "Security",
    body: [
      "We use encryption in transit and at rest, role-restricted access to sensitive data, and routine review of our verification and payment partners' security practices. No system is completely immune to risk, and we encourage two-step verification on your account.",
    ],
  },
  {
    id: "children",
    title: "Children's Privacy",
    body: [
      "Controlled Motives is not directed to anyone under 18, and we do not knowingly collect information from minors. If you believe a minor has created an account, contact us so we can remove it.",
    ],
  },
  {
    id: "changes",
    title: "Changes to this Policy",
    body: [
      "We'll post any update here with a new effective date, and notify you directly if a change materially affects how we use your information.",
    ],
  },
  {
    id: "contact",
    title: "Contact",
    body: [
      "Questions about this Policy can be sent to privacy@controlledmotives.com.",
    ],
  },
];

export default function PrivacyPage() {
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
          margin: 36px 0 0;
          padding: 18px 22px;
          background: var(--parchment);
          color: var(--ink);
          border-left: 3px solid var(--oxblood);
          font-size: 13.5px;
          line-height: 1.55;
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
          <h1>Privacy Policy</h1>
          <div className="effective">Effective date: [insert date]</div>
          <div className="cm-draft-note">
            <strong>Draft template — not yet legal-reviewed.</strong> Because Controlled Motives holds customer funds and collects identity-verification data, this draft should be reviewed by a licensed attorney familiar with financial-privacy and money-transmission law (e.g. GLBA, state privacy statutes) before publishing. Bracketed details, like the effective date and banking-partner name, need to be filled in.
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