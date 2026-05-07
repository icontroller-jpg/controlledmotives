import { useState } from "react";

const CheckIcon = () => (
  <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="#3a7fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <polyline points="2 8 6 12 14 4" />
  </svg>
);

const XIcon = () => (
  <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="#b0afa9" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <line x1="2" y1="2" x2="14" y2="14" />
    <line x1="14" y1="2" x2="2" y2="14" />
  </svg>
);

const ChevronIcon = () => (
  <svg width="16" height="16" viewBox="0 0 16 16" fill="none" strokeWidth="1.8" strokeLinecap="round" stroke="#767672">
    <path d="M3 5l5 5 5-5" />
  </svg>
);

const navItems = [
  {
    label: "Home",
    icon: (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        <path d="M3 12L12 4l9 8" /><path d="M5 10v9a1 1 0 001 1h4v-5h4v5h4a1 1 0 001-1v-9" />
      </svg>
    ),
  },
  {
    label: "Search",
    icon: (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        <circle cx="11" cy="11" r="7" /><path d="M16.5 16.5l4 4" />
      </svg>
    ),
  },
  {
    label: "Create",
    icon: (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        <rect x="3" y="3" width="18" height="18" rx="2" /><circle cx="8.5" cy="8.5" r="1.5" /><path d="M21 15l-5-5L5 21" />
      </svg>
    ),
  },
  {
    label: "Notifications",
    icon: (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        <path d="M18 8a6 6 0 10-12 0c0 7-3 9-3 9h18s-3-2-3-9" /><path d="M13.73 21a2 2 0 01-3.46 0" />
      </svg>
    ),
  },
  {
    label: "Pricing",
    active: true,
    icon: (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
        <rect x="2" y="3" width="20" height="14" rx="2" /><path d="M8 21h8M12 17v4" />
      </svg>
    ),
  },
  {
    label: "Profile",
    icon: (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        <circle cx="12" cy="8" r="4" /><path d="M4 20c0-4 3.582-7 8-7s8 3 8 7" />
      </svg>
    ),
  },
];

const settingsIcon = (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
    <circle cx="12" cy="12" r="3" />
    <path d="M19.4 15a1.65 1.65 0 00.33 1.82l.06.06a2 2 0 010 2.83 2 2 0 01-2.83 0l-.06-.06a1.65 1.65 0 00-1.82-.33 1.65 1.65 0 00-1 1.51V21a2 2 0 01-4 0v-.09A1.65 1.65 0 009 19.4a1.65 1.65 0 00-1.82.33l-.06.06a2 2 0 01-2.83-2.83l.06-.06A1.65 1.65 0 004.68 15a1.65 1.65 0 00-1.51-1H3a2 2 0 010-4h.09A1.65 1.65 0 004.6 9a1.65 1.65 0 00-.33-1.82l-.06-.06a2 2 0 012.83-2.83l.06.06A1.65 1.65 0 009 4.68a1.65 1.65 0 001-1.51V3a2 2 0 014 0v.09a1.65 1.65 0 001 1.51 1.65 1.65 0 001.82-.33l.06-.06a2 2 0 012.83 2.83l-.06.06A1.65 1.65 0 0019.4 9a1.65 1.65 0 001.51 1H21a2 2 0 010 4h-.09a1.65 1.65 0 00-1.51 1z" />
  </svg>
);

const plans = {
  free: {
    name: "Free",
    monthly: { price: "$0", sub: "Always free" },
    annual: { price: "$0", sub: "Always free" },
    features: [
      { text: "3 posts in your first month", included: true },
      { text: "1 post/month after that", included: true },
      { text: "Public profile & feed", included: true },
      { text: "Lazy NFT minting", included: true },
      { text: "Analytics", included: false },
      { text: "Priority support", included: false },
    ],
    btnLabel: "Current plan",
    btnClass: "ghost",
  },
  starter: {
    name: "Starter",
    featured: true,
    badge: "Most popular",
    monthly: { price: "$9", sub: "Billed monthly" },
    annual: { price: "$7", sub: "$86/yr — save $22" },
    features: [
      { text: "20 posts per month", included: true },
      { text: "Public profile & feed", included: true },
      { text: "Lazy NFT minting", included: true },
      { text: "View counts & analytics", included: true },
      { text: "Email support", included: true },
      { text: "Unlimited posts", included: false },
    ],
    btnLabel: "Upgrade to Starter",
    btnClass: "primary",
  },
  pro: {
    name: "Pro",
    monthly: { price: "$24", sub: "Billed monthly" },
    annual: { price: "$19", sub: "$230/yr — save $58" },
    features: [
      { text: "Unlimited posts", included: true },
      { text: "Public profile & feed", included: true },
      { text: "Full NFT minting suite", included: true },
      { text: "Advanced analytics", included: true },
      { text: "Priority support", included: true },
      { text: "Early access to features", included: true },
    ],
    btnLabel: "Upgrade to Pro",
    btnClass: "outline",
  },
};

const faqs = [
  {
    q: "Can I switch plans anytime?",
    a: "Yes — upgrades take effect immediately, downgrades apply at the end of your billing period. No penalties.",
  },
  {
    q: 'What counts as a "post"?',
    a: "Any artwork listing you publish to the feed. Edits to existing posts don't count against your limit.",
  },
  {
    q: "How does lazy NFT minting work?",
    a: "We sign a voucher off-chain when you list. The NFT only mints on-chain when a collector purchases — so you pay zero gas upfront.",
  },
  {
    q: "Is there a free trial for paid plans?",
    a: "The Free plan is yours to keep forever — no credit card required. Paid plans have a 7-day money-back guarantee if you're not satisfied.",
  },
];

function PlanCard({ plan, billing }) {
  const pricing = billing === "annual" ? plan.annual : plan.monthly;
  const btnStyles = {
    ghost: styles.btnGhost,
    primary: styles.btnPrimary,
    outline: styles.btnOutline,
  };

  return (
    <div style={{ ...styles.planCard, ...(plan.featured ? styles.planCardFeatured : {}) }}>
      {plan.badge && <div style={styles.planBadge}>{plan.badge}</div>}
      <p style={styles.planName}>{plan.name}</p>
      <div style={styles.planPriceRow}>
        <span style={styles.planPrice}>{pricing.price}</span>
        <span style={styles.planPeriod}>/mo</span>
      </div>
      <p style={styles.planPriceSub}>{pricing.sub}</p>
      <div style={styles.planDivider} />
      <div style={styles.planFeatures}>
        {plan.features.map((f, i) => (
          <div key={i} style={{ ...styles.featRow, ...(f.included ? {} : styles.featDim) }}>
            <span style={styles.featIcon}>{f.included ? <CheckIcon /> : <XIcon />}</span>
            <span>{f.text}</span>
          </div>
        ))}
      </div>
      <button style={{ ...styles.planBtn, ...btnStyles[plan.btnClass] }}>
        {plan.btnLabel}
      </button>
    </div>
  );
}

function FaqItem({ q, a }) {
  const [open, setOpen] = useState(false);

  return (
    <div
      style={styles.faqItem}
      onClick={() => setOpen(!open)}
    >
      <div style={styles.faqQ}>
        <span>{q}</span>
        <span style={{ ...styles.faqChevron, ...(open ? styles.faqChevronOpen : {}) }}>
          <ChevronIcon />
        </span>
      </div>
      <div style={{ ...styles.faqA, ...(open ? styles.faqAOpen : {}) }}>
        {a}
      </div>
    </div>
  );
}

export default function PricingPage() {
  const [billing, setBilling] = useState("monthly");

  return (
    <div style={styles.shell}>
      {/* Left Nav */}
      <nav style={styles.leftnav} className="leftnav">
        <style>{`
          .leftnav { width: 68px; transition: width 0.22s cubic-bezier(.4,0,.2,1); }
          .leftnav:hover { width: 220px; }
          .leftnav:hover .leftnav-label { opacity: 1; transform: translateX(0); }
          .leftnav-label { opacity: 0; transform: translateX(-6px); transition: opacity 0.22s, transform 0.22s; }
          .nav-item:hover { background: #f4f4f0; color: #111110; }
          .btn-ghost:hover { background: #f4f4f0; }
          .btn-primary:hover { opacity: 0.85; }
          .btn-outline:hover { background: #f0f5ff; }
          .faq-chevron { transition: transform 0.2s; }
          @media (max-width: 700px) {
            .leftnav { display: none !important; }
            .page-content { margin-left: 0 !important; padding: 32px 16px 80px !important; }
            .plans-grid { grid-template-columns: 1fr !important; }
          }
        `}</style>
        <div style={styles.leftnavInner}>
          <ul style={styles.leftnavList}>
            {navItems.map((item) => (
              <li key={item.label}>
                <a
                  href="#"
                  className="nav-item"
                  style={{
                    ...styles.leftnavItem,
                    ...(item.active ? styles.leftnavItemActive : {}),
                  }}
                >
                  <span style={styles.leftnavIcon}>{item.icon}</span>
                  <span className="leftnav-label" style={styles.leftnavLabel}>
                    {item.label}
                  </span>
                </a>
              </li>
            ))}
          </ul>
          <div>
            <a href="#" className="nav-item" style={styles.leftnavItem}>
              <span style={styles.leftnavIcon}>{settingsIcon}</span>
              <span className="leftnav-label" style={styles.leftnavLabel}>Settings</span>
            </a>
          </div>
        </div>
      </nav>

      {/* Page Content */}
      <div className="page-content" style={styles.pageContent}>
        <p style={styles.eyebrow}>Plans</p>
        <h1 style={styles.title}>Every artist deserves a stage</h1>
        <p style={styles.sub}>
          Start free, grow at your pace. Upgrade when you're ready to list more and reach more collectors.
        </p>

        {/* Billing Toggle */}
        <div style={styles.toggleRow}>
          <div
            style={{ ...styles.toggleOpt, ...(billing === "monthly" ? styles.toggleOptActive : {}) }}
            onClick={() => setBilling("monthly")}
          >
            Monthly
          </div>
          <div
            style={{ ...styles.toggleOpt, ...(billing === "annual" ? styles.toggleOptActive : {}) }}
            onClick={() => setBilling("annual")}
          >
            Annual{" "}
            <span style={styles.toggleDiscount}>−20%</span>
          </div>
        </div>

        {/* Plans Grid */}
        <div className="plans-grid" style={styles.plansGrid}>
          {Object.values(plans).map((plan) => (
            <PlanCard key={plan.name} plan={plan} billing={billing} />
          ))}
        </div>

        {/* FAQ */}
        <div style={styles.faqSection}>
          <p style={styles.faqTitle}>Questions</p>
          {faqs.map((faq, i) => (
            <FaqItem key={i} q={faq.q} a={faq.a} />
          ))}
        </div>

        <p style={styles.guarantee}>
          <strong style={{ color: "#111110", fontWeight: 500 }}>7-day money-back guarantee</strong> on all paid plans.
          <br />
          No questions asked. Cancel anytime from your settings.
        </p>
      </div>
    </div>
  );
}

const styles = {
  shell: {
    display: "flex",
    minHeight: "100vh",
    background: "#fafaf8",
    fontFamily: "'DM Sans', system-ui, sans-serif",
    boxSizing: "border-box",
  },
  leftnav: {
    position: "fixed",
    top: 0,
    left: 0,
    height: "100vh",
    zIndex: 300,
    overflow: "hidden",
    marginTop: 0,
  },
  leftnavInner: {
    width: 220,
    height: "100%",
    display: "flex",
    flexDirection: "column",
    justifyContent: "space-between",
    background: "#fafaf8",
    borderRight: "0.5px solid rgba(0,0,0,0.08)",
    padding: "16px 12px 20px",
  },
  leftnavList: {
    display: "flex",
    flexDirection: "column",
    gap: 2,
    listStyle: "none",
    margin: 0,
    padding: 0,
  },
  leftnavItem: {
    display: "flex",
    alignItems: "center",
    gap: 14,
    padding: "11px 8px",
    borderRadius: 12,
    color: "#767672",
    textDecoration: "none",
    whiteSpace: "nowrap",
    overflow: "hidden",
    transition: "background 0.18s, color 0.18s",
  },
  leftnavItemActive: {
    background: "#f4f4f0",
    color: "#111110",
    fontWeight: 500,
  },
  leftnavIcon: {
    width: 36,
    height: 36,
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    flexShrink: 0,
  },
  leftnavLabel: {
    fontSize: 14,
    whiteSpace: "nowrap",
  },
  pageContent: {
    marginLeft: 68,
    flex: 1,
    display: "flex",
    flexDirection: "column",
    alignItems: "center",
    padding: "48px 24px 80px",
  },
  eyebrow: {
    fontSize: 12,
    fontWeight: 500,
    letterSpacing: "0.06em",
    color: "#767672",
    textTransform: "uppercase",
    marginBottom: 12,
    textAlign: "center",
  },
  title: {
    fontSize: 32,
    fontWeight: 400,
    color: "#111110",
    fontFamily: "'DM Serif Display', Georgia, serif",
    textAlign: "center",
    marginBottom: 8,
    letterSpacing: "-0.01em",
  },
  sub: {
    fontSize: 15,
    color: "#767672",
    textAlign: "center",
    marginBottom: 40,
    maxWidth: 420,
    lineHeight: 1.6,
  },
  toggleRow: {
    display: "flex",
    alignItems: "center",
    gap: 10,
    marginBottom: 40,
    background: "#fff",
    border: "0.5px solid rgba(0,0,0,0.08)",
    borderRadius: 40,
    padding: "5px 6px",
  },
  toggleOpt: {
    fontSize: 13,
    padding: "6px 18px",
    borderRadius: 40,
    cursor: "pointer",
    color: "#767672",
    transition: "background 0.18s, color 0.18s",
    userSelect: "none",
    display: "flex",
    alignItems: "center",
    gap: 4,
  },
  toggleOptActive: {
    background: "#111110",
    color: "#fff",
    fontWeight: 500,
  },
  toggleDiscount: {
    fontSize: 11,
    color: "#3a7fff",
    fontWeight: 500,
  },
  plansGrid: {
    display: "grid",
    gridTemplateColumns: "repeat(3, 1fr)",
    gap: 16,
    width: "100%",
    maxWidth: 860,
    alignItems: "start",
  },
  planCard: {
    background: "#fff",
    border: "0.5px solid rgba(0,0,0,0.08)",
    borderRadius: 16,
    padding: "28px 24px 24px",
    display: "flex",
    flexDirection: "column",
    position: "relative",
  },
  planCardFeatured: {
    border: "2px solid rgba(58,127,255,0.35)",
  },
  planBadge: {
    position: "absolute",
    top: -13,
    left: "50%",
    transform: "translateX(-50%)",
    background: "#3a7fff",
    color: "#fff",
    fontSize: 11,
    fontWeight: 500,
    padding: "4px 14px",
    borderRadius: 20,
    whiteSpace: "nowrap",
    letterSpacing: "0.02em",
  },
  planName: {
    fontSize: 13,
    fontWeight: 500,
    color: "#767672",
    letterSpacing: "0.04em",
    textTransform: "uppercase",
    marginBottom: 16,
  },
  planPriceRow: {
    display: "flex",
    alignItems: "baseline",
    gap: 4,
    marginBottom: 6,
  },
  planPrice: {
    fontSize: 38,
    fontWeight: 400,
    color: "#111110",
    fontFamily: "'DM Serif Display', Georgia, serif",
    letterSpacing: "-0.02em",
  },
  planPeriod: {
    fontSize: 14,
    color: "#b0afa9",
  },
  planPriceSub: {
    fontSize: 12,
    color: "#b0afa9",
    marginBottom: 20,
    minHeight: 16,
  },
  planDivider: {
    height: 0.5,
    background: "rgba(0,0,0,0.08)",
    margin: "0 0 20px",
  },
  planFeatures: {
    display: "flex",
    flexDirection: "column",
    gap: 11,
    marginBottom: 28,
    flex: 1,
  },
  featRow: {
    display: "flex",
    alignItems: "flex-start",
    gap: 10,
    fontSize: 13.5,
    color: "#111110",
    lineHeight: 1.45,
  },
  featDim: {
    color: "#b0afa9",
  },
  featIcon: {
    flexShrink: 0,
    marginTop: 1,
    display: "flex",
  },
  planBtn: {
    width: "100%",
    padding: 12,
    borderRadius: 10,
    fontSize: 14,
    fontWeight: 500,
    textAlign: "center",
    cursor: "pointer",
    border: "none",
    transition: "opacity 0.18s, background 0.18s",
  },
  btnGhost: {
    background: "transparent",
    border: "0.5px solid rgba(0,0,0,0.14)",
    color: "#111110",
  },
  btnPrimary: {
    background: "#111110",
    color: "#fff",
  },
  btnOutline: {
    background: "transparent",
    border: "0.5px solid #3a7fff",
    color: "#3a7fff",
  },
  faqSection: {
    width: "100%",
    maxWidth: 600,
    marginTop: 64,
  },
  faqTitle: {
    fontSize: 20,
    fontWeight: 400,
    fontFamily: "'DM Serif Display', Georgia, serif",
    color: "#111110",
    marginBottom: 24,
    textAlign: "center",
  },
  faqItem: {
    borderTop: "0.5px solid rgba(0,0,0,0.08)",
    padding: "16px 0",
    cursor: "pointer",
  },
  faqQ: {
    display: "flex",
    justifyContent: "space-between",
    alignItems: "center",
    fontSize: 14,
    color: "#111110",
    fontWeight: 500,
    gap: 12,
  },
  faqChevron: {
    flexShrink: 0,
    transition: "transform 0.2s",
    display: "flex",
  },
  faqChevronOpen: {
    transform: "rotate(180deg)",
  },
  faqA: {
    fontSize: 13.5,
    color: "#767672",
    lineHeight: 1.6,
    maxHeight: 0,
    overflow: "hidden",
    transition: "max-height 0.3s ease, padding 0.2s",
  },
  faqAOpen: {
    maxHeight: 200,
    paddingTop: 10,
  },
  guarantee: {
    marginTop: 40,
    textAlign: "center",
    fontSize: 13,
    color: "#767672",
    lineHeight: 1.7,
  },
};