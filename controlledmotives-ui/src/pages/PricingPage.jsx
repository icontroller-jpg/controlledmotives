import { useState, useEffect } from "react";
import "./PricingPage.css";
import api from "../api";

const CheckIcon = () => (
  <svg
    width="15"
    height="15"
    viewBox="0 0 16 16"
    fill="none"
    stroke="#3a7fff"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
  >
    <polyline points="2 8 6 12 14 4" />
  </svg>
);

const XIcon = () => (
  <svg
    width="15"
    height="15"
    viewBox="0 0 16 16"
    fill="none"
    stroke="#b0afa9"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
  >
    <line x1="2" y1="2" x2="14" y2="14" />
    <line x1="14" y1="2" x2="2" y2="14" />
  </svg>
);

const ChevronIcon = () => (
  <svg
    width="16"
    height="16"
    viewBox="0 0 16 16"
    fill="none"
    strokeWidth="1.8"
    strokeLinecap="round"
    stroke="#767672"
  >
    <path d="M3 5l5 5 5-5" />
  </svg>
);

// ── Razorpay Checkout.js loader ──────────────────────────────────────────
// Duplicated from BuyArtwork.jsx (not exported there) to match the
// existing pattern. Worth extracting to a shared module if a third
// call site shows up.
const RAZORPAY_SCRIPT_URL = "https://checkout.razorpay.com/v1/checkout.js";
let razorpayScriptPromise = null;

function loadRazorpayScript() {
  if (window.Razorpay) return Promise.resolve(true);
  if (razorpayScriptPromise) return razorpayScriptPromise;

  razorpayScriptPromise = new Promise((resolve) => {
    const script = document.createElement("script");
    script.src = RAZORPAY_SCRIPT_URL;
    script.onload = () => resolve(true);
    script.onerror = () => resolve(false);
    document.body.appendChild(script);
  });

  return razorpayScriptPromise;
}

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
    monthly: { price: "$2", sub: "Billed monthly" },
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
    monthly: { price: "$14", sub: "Billed monthly" },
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
    a: "Yes — upgrades take effect immediately, downgrades apply at the end of your billing period.",
  },
  {
    q: 'What counts as a "post"?',
    a: "Any artwork listing you publish to the feed.",
  },
  {
    q: "How does lazy NFT minting work?",
    a: "NFTs mint only when purchased — no upfront gas fees.",
  },
  {
    q: "Is there a free trial for paid plans?",
    a: "Paid plans include a 7-day money-back guarantee.",
  },
];

function PlanCard({ plan, billing, onSubscribe, loading, currentPlan }) {
  const pricing   = billing === "annual" ? plan.annual : plan.monthly;
  const planKey   = plan.name.toLowerCase();
  const isCurrent = currentPlan === planKey;

  return (
    <div className={`plan-card${plan.featured ? " plan-card--featured" : ""}`}>
      {plan.badge && <div className="plan-badge">{plan.badge}</div>}

      <p className="plan-name">{plan.name}</p>

      <div className="plan-price-row">
        <span className="plan-price">{pricing.price}</span>
        <span className="plan-period">/mo</span>
      </div>

      <p className="plan-price-sub">{pricing.sub}</p>

      <div className="plan-divider" />

      <div className="plan-features">
        {plan.features.map((f, i) => (
          <div key={i} className={`feat-row${f.included ? "" : " feat-dim"}`}>
            <span className="feat-icon">
              {f.included ? <CheckIcon /> : <XIcon />}
            </span>
            <span>{f.text}</span>
          </div>
        ))}
      </div>

      <button
        className={`plan-btn plan-btn--${plan.btnClass}`}
        onClick={() => onSubscribe(`${planKey}_${billing}`)}
        disabled={loading || isCurrent || planKey === 'free'}
      >
        {isCurrent
          ? "✓ Current plan"
          : loading
          ? "Loading..."
          : plan.btnLabel}
      </button>
    </div>
  );
}

function FaqItem({ q, a }) {
  const [open, setOpen] = useState(false);

  return (
    <div className="faq-item" onClick={() => setOpen(!open)}>
      <div className="faq-q">
        <span>{q}</span>
        <span className={`faq-chevron${open ? " open" : ""}`}>
          <ChevronIcon />
        </span>
      </div>
      <div className={`faq-a${open ? " open" : ""}`}>{a}</div>
    </div>
  );
}

export default function PricingPage() {
  const [billing,     setBilling]     = useState("monthly");
  const [loading,     setLoading]     = useState(false);
  const [currentPlan, setCurrentPlan] = useState(null);
  const [toast,       setToast]       = useState(null);

  const showToast = (msg, type = 'success') => {
    setToast({ msg, type });
    setTimeout(() => setToast(null), 4000);
  };

  const fetchPlan = async () => {
    try {
      const data = await api.getMyPlan();
      setCurrentPlan(data.name);
      return data.name;
    } catch {
      return null;
    }
  };

  // Inline checkout never leaves this page, so there's no redirect-back
  // (?success=/&cancelled=) to parse anymore — just load the current plan.
  useEffect(() => {
    fetchPlan();
  }, []);

  async function handleSubscribe(plan) {
    if (plan.startsWith('free')) return;

    setLoading(true);

    const scriptLoaded = await loadRazorpayScript();
    if (!scriptLoaded) {
      showToast('Could not load the payment widget. Check your connection and try again.', 'error');
      setLoading(false);
      return;
    }

    let order;
    try {
      // content_type: 'subscription' — mirrors BuyArtwork's
      // { content_type, item_id } contract. item_id is the plan key,
      // e.g. "starter_monthly". Backend needs a matching branch to
      // price this — not verified here.
      order = await api.createRazorpayOrder({
        content_type: 'subscription',
        item_id: plan,
      });
    } catch (err) {
      console.error(err);
      showToast(err.message || 'Subscription failed. Please try again.', 'error');
      setLoading(false);
      return;
    }

    const rzp = new window.Razorpay({
      key:         order.key,
      order_id:    order.order_id,
      amount:      order.amount,
      currency:    order.currency,
      name:        order.name,
      description: order.description,
      theme: { color: '#3a7fff' },

      handler: async (response) => {
        showToast('⏳ Confirming your payment…', 'info');
        try {
          await api.verifyRazorpayPayment({
            razorpay_order_id:   response.razorpay_order_id,
            razorpay_payment_id: response.razorpay_payment_id,
            razorpay_signature:  response.razorpay_signature,
          });
          const newPlan = await fetchPlan();
          if (newPlan && newPlan !== 'free') {
            showToast(`✅ You're now on the ${newPlan} plan!`);
          } else {
            showToast('Payment received — plan activating shortly.', 'info');
          }
        } catch (err) {
          showToast(err.message || 'Payment verification failed. Contact support if you were charged.', 'error');
        } finally {
          setLoading(false);
        }
      },

      modal: {
        ondismiss: () => setLoading(false),
      },
    });

    rzp.on('payment.failed', () => {
      showToast('Payment failed. Please try again.', 'error');
      setLoading(false);
    });

    rzp.open();
  }

  return (
    <div className="pricing-shell">

      {/* ── Toast ── */}
      {toast && (
        <div className={`pricing-toast pricing-toast--${toast.type}`}>
          {toast.msg}
        </div>
      )}

      <div className="page-content">
        <p className="pricing-eyebrow">Plans</p>

        <h1 className="pricing-title">Every artist deserves a stage</h1>

        <p className="pricing-sub">
          Start free, grow at your pace. Upgrade when you're ready to list
          more and reach more collectors.
        </p>

        <div className="toggle-row">
          <div
            className={`toggle-opt${billing === "monthly" ? " active" : ""}`}
            onClick={() => setBilling("monthly")}
          >
            Monthly
          </div>
          <div
            className={`toggle-opt${billing === "annual" ? " active" : ""}`}
            onClick={() => setBilling("annual")}
          >
            Annual <span className="toggle-discount">−20%</span>
          </div>
        </div>

        <div className="plans-grid">
          {Object.values(plans).map((plan) => (
            <PlanCard
              key={plan.name}
              plan={plan}
              billing={billing}
              onSubscribe={handleSubscribe}
              loading={loading}
              currentPlan={currentPlan}
            />
          ))}
        </div>

        <div className="faq-section">
          <p className="faq-title">Questions</p>
          {faqs.map((faq, i) => (
            <FaqItem key={i} q={faq.q} a={faq.a} />
          ))}
        </div>

        <p className="guarantee">
          <strong>7-day money-back guarantee</strong> on all paid plans.
          <br />
          Cancel anytime from your settings.
        </p>
      </div>
    </div>
  );
}