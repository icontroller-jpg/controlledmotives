import { useState, useEffect } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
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
  const [searchParams] = useSearchParams();
  const navigate       = useNavigate();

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

  useEffect(() => {
    const success   = searchParams.get('success');
    const cancelled = searchParams.get('cancelled');

    // Clean URL immediately
    if (success || cancelled) {
      navigate('/pricing', { replace: true });
    }

    if (success) {
      // First fetch — webhook may already have fired
      fetchPlan().then(plan => {
        if (plan && plan !== 'free') {
          showToast(`✅ You're now on the ${plan} plan!`);
        } else {
          // Webhook can be a few seconds behind the redirect
          showToast('⏳ Confirming your payment…', 'info');
          setTimeout(async () => {
            const retryPlan = await fetchPlan();
            if (retryPlan && retryPlan !== 'free') {
              showToast(`✅ You're now on the ${retryPlan} plan!`);
            } else {
              showToast('Payment received — plan activating shortly.', 'info');
            }
          }, 3500);
        }
      });
    } else if (cancelled) {
      showToast('Payment cancelled.', 'error');
      fetchPlan();
    } else {
      fetchPlan();
    }
  }, []);

  async function handleSubscribe(plan) {
    try {
      if (plan.startsWith('free')) return;
      setLoading(true);
      const response = await api.subscribe(plan);
      if (response?.checkout_url) {
        window.location.href = response.checkout_url;
      } else {
        showToast('No checkout URL returned.', 'error');
      }
    } catch (err) {
      console.error(err);
      showToast('Subscription failed. Please try again.', 'error');
    } finally {
      setLoading(false);
    }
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