import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import './Landing.css';

// Where the quiet call to action leads: the invitation request form.
const INVITE_TO = '/invitation';

// Visually hidden but still read by crawlers and screen readers.
const VISUALLY_HIDDEN = {
  position: 'absolute', width: '1px', height: '1px', padding: 0, margin: '-1px',
  overflow: 'hidden', clip: 'rect(0, 0, 0, 0)', whiteSpace: 'nowrap', border: 0,
};

/* ── Photography: set a path or URL to replace a drawn scene. Empty = drawn scene. ── */
const IMAGES = {
  hero: '/images/hero.jpg',  // opening gallery photograph
  work: '/images/work.jpg',            // "Art begins as an encounter" (portrait 4:5)
  ownership: '/images/ownership.jpg',  // "To own is to be entrusted"
  studio: '/images/studio.jpg',        // "The maker, before the market" (landscape 5:4)
  gallery: '/images/gallery.jpg',      // "Distinguished galleries" (landscape 5:4)
  room: '/images/room.jpg',            // private viewing room (the lantern reveals this)
};

// Shows the photograph; if the file is missing or fails to load, falls back
// to the drawn scene instead of leaving a blank section.
function Scene({ src, children }) {
  const [failed, setFailed] = useState(false);
  if (!src || failed) return children;
  return <img className="lx-img" src={src} alt="" onError={() => setFailed(true)} />;
}

/* ── Scenes (drawn stand-ins) ── */

function HeroScene() {
  return (
    <svg viewBox="0 0 1600 900" preserveAspectRatio="xMidYMid slice" width="100%" height="100%" aria-hidden="true">
      <defs>
        <linearGradient id="hWall" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#1b1815" /><stop offset=".75" stopColor="#3a332b" /><stop offset="1" stopColor="#262019" /></linearGradient>
        <linearGradient id="hFloor" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#2b251d" /><stop offset="1" stopColor="#0b0a09" /></linearGradient>
        <linearGradient id="hShaft" x1="0" y1="0" x2=".5" y2="1"><stop offset="0" stopColor="#f6e2b4" stopOpacity=".5" /><stop offset="1" stopColor="#f6e2b4" stopOpacity=".05" /></linearGradient>
        <radialGradient id="hVig" cx=".55" cy=".45" r=".75"><stop offset=".45" stopColor="#000" stopOpacity="0" /><stop offset="1" stopColor="#000" stopOpacity=".78" /></radialGradient>
        <filter id="hB1" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="16" /></filter>
        <filter id="hB2" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="7" /></filter>
        <filter id="hGrain" x="0" y="0" width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="2" seed="4" /><feColorMatrix values="0 0 0 0 .6  0 0 0 0 .55  0 0 0 0 .48  0 0 0 .5 0" /></filter>
      </defs>
      <rect width="1600" height="650" fill="url(#hWall)" />
      <rect y="650" width="1600" height="250" fill="url(#hFloor)" />
      <rect y="640" width="1600" height="10" fill="#14110e" />
      <polygon points="330,-10 470,-10 820,650 600,650" fill="url(#hShaft)" filter="url(#hB1)" />
      <polygon points="560,60 770,60 830,650 600,650" fill="#f0d9a8" opacity=".2" filter="url(#hB1)" />
      <polygon points="600,650 830,650 990,860 500,860" fill="#f4dfb0" opacity=".26" filter="url(#hB1)" />
      <rect x="160" y="250" width="200" height="290" fill="#0f0e0d" />
      <rect x="170" y="262" width="180" height="266" fill="#223130" />
      <rect x="170" y="262" width="180" height="90" fill="#35504b" opacity=".8" />
      <rect x="892" y="202" width="440" height="380" fill="#0b0a09" opacity=".8" filter="url(#hB2)" />
      <rect x="900" y="190" width="440" height="380" fill="#171310" />
      <rect x="930" y="220" width="380" height="320" fill="#5e3b29" />
      <rect x="930" y="220" width="380" height="150" fill="#b07a42" opacity=".9" filter="url(#hB2)" />
      <rect x="930" y="395" width="380" height="145" fill="#241914" filter="url(#hB2)" />
      <rect x="930" y="220" width="380" height="320" fill="#f6e2b4" opacity=".07" />
      <rect x="930" y="690" width="380" height="24" fill="#12100d" />
      <rect x="930" y="690" width="380" height="3" fill="#6a5b46" />
      <rect x="950" y="714" width="14" height="40" fill="#0d0b09" />
      <rect x="1276" y="714" width="14" height="40" fill="#0d0b09" />
      <circle cx="700" cy="592" r="16" fill="#080706" />
      <path d="M683 612 q17 -7 34 0 l8 92 l-7 0 l-4 80 h-9 l-3 -70 l-3 70 h-9 l-4 -80 l-7 0 z" fill="#080706" />
      <rect width="1600" height="900" filter="url(#hGrain)" opacity=".3" />
      <rect width="1600" height="900" fill="url(#hVig)" />
    </svg>
  );
}

function PlasterScene() {
  return (
    <svg viewBox="0 0 800 1000" preserveAspectRatio="xMidYMid slice" width="100%" height="100%" aria-hidden="true">
      <defs>
        <filter id="aPlaster" x="0" y="0" width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency=".010 .018" numOctaves="5" seed="7" result="n" /><feDiffuseLighting in="n" surfaceScale="9" diffuseConstant="1.05" lightingColor="#efe0c2"><feDistantLight azimuth="215" elevation="24" /></feDiffuseLighting></filter>
        <filter id="aPaint" x="0" y="0" width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency=".035 .05" numOctaves="4" seed="11" result="n" /><feDiffuseLighting in="n" surfaceScale="5" diffuseConstant="1.1" lightingColor="#a9714a"><feDistantLight azimuth="215" elevation="26" /></feDiffuseLighting></filter>
        <filter id="aShadow" x="-20%" y="-20%" width="150%" height="150%"><feGaussianBlur stdDeviation="22" /></filter>
        <linearGradient id="aFall" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#000" stopOpacity="0" /><stop offset="1" stopColor="#000" stopOpacity=".55" /></linearGradient>
      </defs>
      <rect width="800" height="1000" filter="url(#aPlaster)" />
      <rect x="170" y="190" width="520" height="680" fill="#000" opacity=".5" filter="url(#aShadow)" />
      <rect x="150" y="150" width="520" height="680" filter="url(#aPaint)" />
      <rect width="800" height="1000" fill="url(#aFall)" />
    </svg>
  );
}

function PlinthScene() {
  return (
    <svg viewBox="0 0 1600 900" preserveAspectRatio="xMidYMid slice" width="100%" height="100%" aria-hidden="true">
      <defs>
        <linearGradient id="oCone" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#f6e2b4" stopOpacity=".5" /><stop offset="1" stopColor="#f6e2b4" stopOpacity=".06" /></linearGradient>
        <linearGradient id="oPlinth" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stopColor="#9c8d77" /><stop offset=".55" stopColor="#d8ccb7" /><stop offset="1" stopColor="#6e6252" /></linearGradient>
        <radialGradient id="oStone" cx=".35" cy=".3" r=".8"><stop offset="0" stopColor="#f3ead9" /><stop offset=".6" stopColor="#b2a58f" /><stop offset="1" stopColor="#50473b" /></radialGradient>
        <radialGradient id="oVig" cx=".6" cy=".5" r=".75"><stop offset=".4" stopColor="#000" stopOpacity="0" /><stop offset="1" stopColor="#000" stopOpacity=".85" /></radialGradient>
        <filter id="oB" x="-30%" y="-10%" width="160%" height="120%"><feGaussianBlur stdDeviation="20" /></filter>
        <filter id="oB2"><feGaussianBlur stdDeviation="10" /></filter>
      </defs>
      <rect width="1600" height="900" fill="#0d0c0b" />
      <polygon points="1000,-10 1160,-10 1360,700 800,700" fill="url(#oCone)" filter="url(#oB)" />
      <ellipse cx="1080" cy="760" rx="300" ry="38" fill="#f1dcaa" opacity=".3" filter="url(#oB2)" />
      <rect x="0" y="770" width="1600" height="130" fill="#080807" />
      <rect x="980" y="560" width="200" height="210" fill="url(#oPlinth)" />
      <rect x="980" y="560" width="200" height="6" fill="#efe6d3" />
      <path d="M1010 556 C1000 490 1040 430 1085 428 C1130 426 1165 480 1152 556 Z" fill="url(#oStone)" />
      <rect width="1600" height="900" fill="url(#oVig)" />
    </svg>
  );
}

function StudioScene() {
  return (
    <svg viewBox="0 0 1000 800" preserveAspectRatio="xMidYMid slice" width="100%" height="100%" aria-hidden="true">
      <defs>
        <linearGradient id="sWall" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#2a241e" /><stop offset="1" stopColor="#4a4034" /></linearGradient>
        <linearGradient id="sPane" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#fff3d6" /><stop offset="1" stopColor="#f0d7a0" /></linearGradient>
        <linearGradient id="sFloor" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#3b3329" /><stop offset="1" stopColor="#17130f" /></linearGradient>
        <filter id="sB" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="6" /></filter>
        <filter id="sB2" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="30" /></filter>
      </defs>
      <rect width="1000" height="800" fill="url(#sWall)" />
      <rect y="560" width="1000" height="240" fill="url(#sFloor)" />
      <rect x="90" y="90" width="420" height="440" fill="#f6e4b8" opacity=".5" filter="url(#sB2)" />
      <rect x="110" y="110" width="380" height="400" fill="#171310" />
      <rect x="124" y="124" width="112" height="372" fill="url(#sPane)" />
      <rect x="250" y="124" width="112" height="372" fill="url(#sPane)" />
      <rect x="376" y="124" width="100" height="372" fill="url(#sPane)" />
      <polygon points="124,560 236,560 420,760 150,760" fill="#f5dfaf" opacity=".34" filter="url(#sB)" />
      <polygon points="250,560 362,560 590,760 440,760" fill="#f5dfaf" opacity=".34" filter="url(#sB)" />
      <path d="M690 330 L640 700 M780 330 L830 700 M735 330 L735 640" stroke="#0c0a08" strokeWidth="9" fill="none" />
      <rect x="650" y="300" width="170" height="230" fill="#0f0d0b" />
      <rect x="650" y="300" width="170" height="230" fill="#e8c98f" opacity=".1" />
      <rect x="640" y="534" width="190" height="10" fill="#0c0a08" />
      <rect width="1000" height="800" fill="#000" opacity=".12" />
    </svg>
  );
}

function CorridorScene() {
  return (
    <svg viewBox="0 0 1000 800" preserveAspectRatio="xMidYMid slice" width="100%" height="100%" aria-hidden="true">
      <defs>
        <linearGradient id="gL" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stopColor="#1a1613" /><stop offset="1" stopColor="#6b5a45" /></linearGradient>
        <linearGradient id="gR" x1="1" y1="0" x2="0" y2="0"><stop offset="0" stopColor="#110f0d" /><stop offset="1" stopColor="#4a3e30" /></linearGradient>
        <linearGradient id="gF" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stopColor="#0d0b09" /><stop offset="1" stopColor="#7d6b52" /></linearGradient>
        <linearGradient id="gC" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#0a0908" /><stop offset="1" stopColor="#2b241d" /></linearGradient>
        <filter id="gB" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="26" /></filter>
      </defs>
      <polygon points="0,0 430,345 430,485 0,800" fill="url(#gL)" />
      <polygon points="1000,0 570,345 570,485 1000,800" fill="url(#gR)" />
      <polygon points="0,0 1000,0 570,345 430,345" fill="url(#gC)" />
      <polygon points="0,800 1000,800 570,485 430,485" fill="url(#gF)" />
      <ellipse cx="500" cy="415" rx="150" ry="120" fill="#f6e2b4" opacity=".55" filter="url(#gB)" />
      <rect x="430" y="345" width="140" height="140" fill="#f7e6bf" />
      <rect x="200" y="130" width="600" height="540" fill="none" stroke="#0b0a08" strokeWidth="22" />
      <rect x="320" y="230" width="360" height="340" fill="none" stroke="#0b0a08" strokeWidth="14" />
      <rect x="390" y="300" width="220" height="220" fill="none" stroke="#0b0a08" strokeWidth="9" />
    </svg>
  );
}

function RoomScene() {
  return (
    <svg viewBox="0 0 1600 860" preserveAspectRatio="xMidYMid slice" width="100%" height="100%" aria-hidden="true">
      <defs>
        <filter id="vB" x="-10%" y="-10%" width="120%" height="120%"><feGaussianBlur stdDeviation="7" /></filter>
        <linearGradient id="vFloor" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#2a231b" /><stop offset="1" stopColor="#0c0a08" /></linearGradient>
      </defs>
      <rect width="1600" height="860" fill="#3a3229" />
      <rect y="640" width="1600" height="220" fill="url(#vFloor)" />
      <rect y="632" width="1600" height="8" fill="#15110d" />
      <rect x="150" y="190" width="240" height="330" fill="#120f0c" />
      <rect x="164" y="204" width="212" height="302" fill="#2c3d3a" />
      <rect x="164" y="204" width="212" height="110" fill="#4d6b63" filter="url(#vB)" />
      <rect x="520" y="270" width="200" height="200" fill="#120f0c" />
      <rect x="534" y="284" width="172" height="172" fill="#8c5a38" />
      <circle cx="620" cy="370" r="46" fill="#e1c07e" filter="url(#vB)" />
      <rect x="900" y="110" width="560" height="470" fill="#120f0c" />
      <rect x="926" y="136" width="508" height="418" fill="#6a4331" />
      <rect x="926" y="136" width="508" height="190" fill="#c58b48" filter="url(#vB)" />
      <rect x="926" y="370" width="508" height="184" fill="#2a1d17" filter="url(#vB)" />
      <rect x="960" y="672" width="440" height="26" fill="#0f0d0a" />
      <rect x="960" y="672" width="440" height="3" fill="#6a5b46" />
    </svg>
  );
}

/* ── Page ────────────────────────────────────────────────────── */
export default function Home() {
  // null = resting position; otherwise pixel offset inside the viewing room.
  const [lamp, setLamp] = useState(null);

  // smooth in-page anchors for this page only
  useEffect(() => {
    const el = document.documentElement;
    const prev = el.style.scrollBehavior;
    el.style.scrollBehavior = 'smooth';
    // safety: never leave the hero held if the splash didn't release the page
    const release = setTimeout(() => el.removeAttribute('data-splash'), 4000);
    return () => { clearTimeout(release); el.style.scrollBehavior = prev; };
  }, []);

  const track = (x, y, el) => {
    const r = el.getBoundingClientRect();
    setLamp({ x: Math.round(x - r.left), y: Math.round(y - r.top) });
  };

  const lx = lamp ? `${lamp.x}px` : '66%';
  const ly = lamp ? `${lamp.y}px` : '46%';
  const lantern = `radial-gradient(circle 300px at ${lx} ${ly}, rgba(7,6,5,0) 0%, rgba(7,6,5,.5) 45%, rgba(7,6,5,.94) 100%)`;

  return (
    <div className="lx" id="top">
      {/* ── Hero ── */}
      <header className="lx-hero">
        <div className="lx-hero-scene"><Scene src={IMAGES.hero}><HeroScene /></Scene></div>
        <div className="lx-hero-shade" />
        <div className="lx-hero-copy">
          <h1 className="lx-h1">
            <span style={VISUALLY_HIDDEN}>Controlled Motives: Luxury Art Marketplace. </span>
            A World Beyond the Visible.
          </h1>
          <p className="lx-sub">A private institution for art, held in trust.</p>
        </div>
      </header>

      <main>
        {/* ── Prologue ── */}
        <section className="lx-ivory lx-prologue">
          <div className="lx-prologue-in">
            <p className="lx-lede">Some works are not meant to be found. They are meant to be arrived at.</p>
            <p className="lx-p">Controlled Motives is a quiet house for art, where the work, the people who make it and the people who keep it are known to one another.</p>
          </div>
        </section>

        {/* ── Art ── */}
        <section id="the-work" className="lx-stone lx-sec">
          <div className="lx-wrap lx-row">
            <div className="lx-media" style={{ flex: '1 1 440px', aspectRatio: '4 / 5', background: '#b9a98f' }}><Scene src={IMAGES.work}><PlasterScene /></Scene></div>
            <div className="lx-text">
              <h2 className="lx-h2">Art begins as an encounter.</h2>
              <p className="lx-p">Before it is catalogued, valued or named, a work is a presence in a room. We begin there, with light, with silence, and with time enough to look.</p>
              <p className="lx-note">Nothing here is hurried toward a decision.</p>
            </div>
          </div>
        </section>

        {/* ── Provenance ── */}
        <section id="provenance" className="lx-ivory lx-sec">
          <div className="lx-wrap">
            <h2 className="lx-big">Where a work has been is part of what it is.</h2>
            <p className="lx-p" style={{ maxWidth: '50ch', marginTop: 36 }}>Each work arrives with its record: who made it, who held it, who cared for it. We keep that history complete and legible, so that what you see is also what you can trust.</p>
            <div className="lx-chain">
              <div className="lx-step"><div className="lx-dot" /><p className="lx-step-t">The studio</p><p className="lx-step-c">The hand that made it.</p></div>
              <div className="lx-step"><div className="lx-dot" /><p className="lx-step-t">The gallery</p><p className="lx-step-c">The eye that shaped its path.</p></div>
              <div className="lx-step"><div className="lx-dot" /><p className="lx-step-t">The collection</p><p className="lx-step-c">The rooms that kept it.</p></div>
              <div className="lx-step"><div className="lx-dot lx-dot--open" /><p className="lx-step-t lx-step-t--you">Yours</p><p className="lx-step-c">The care that continues it.</p></div>
            </div>
          </div>
        </section>

        {/* ── Ownership ── */}
        <section className="lx-full">
          <Scene src={IMAGES.ownership}><PlinthScene /></Scene>
          <div className="lx-full-copy">
            <h2 className="lx-h2">To own is to be entrusted.</h2>
            <p className="lx-p">A work does not belong to its owner so much as it is placed in their care, for a time. We prepare that handover with the same attention the artist gave to the making.</p>
          </div>
        </section>

        {/* ── Artists ── */}
        <section id="artists" className="lx-stone lx-sec">
          <div className="lx-wrap lx-row lx-row--rev">
            <div className="lx-text">
              <h2 className="lx-h2">The maker, before the market.</h2>
              <p className="lx-p">We follow artists into their studios and listen first. Their intentions travel with the work, in their own words and in their own order.</p>
              <p className="lx-p" style={{ marginTop: 24 }}>Painters, sculptors, photographers and makers of work that has no name yet.</p>
            </div>
            <div className="lx-media" style={{ flex: '1.2 1 480px', aspectRatio: '5 / 4', background: '#2a241d' }}><Scene src={IMAGES.studio}><StudioScene /></Scene></div>
          </div>
        </section>

        {/* ── Galleries ── */}
        <section id="galleries" className="lx-charcoal lx-sec">
          <div className="lx-wrap lx-row">
            <div className="lx-media" style={{ flex: '1.2 1 480px', aspectRatio: '5 / 4', background: '#0d0c0b' }}><Scene src={IMAGES.gallery}><CorridorScene /></Scene></div>
            <div className="lx-text">
              <h2 className="lx-h2">Distinguished galleries, introduced in person.</h2>
              <p className="lx-p">The galleries we work with are chosen for their conviction and their care. Each presents its artists here as it would in its own rooms: slowly, and in full.</p>
            </div>
          </div>
        </section>

        {/* ── Private viewing ── */}
        <section
          id="private-viewing"
          className="lx-full lx-view"
          onMouseMove={e => track(e.clientX, e.clientY, e.currentTarget)}
          onTouchMove={e => { const t = e.touches[0]; if (t) track(t.clientX, t.clientY, e.currentTarget); }}
          onMouseLeave={() => setLamp(null)}
          onTouchEnd={() => setLamp(null)}
        >
          <Scene src={IMAGES.room}><RoomScene /></Scene>
          <div className="lx-lantern" style={{ background: lantern }} />
          <div className="lx-full-copy">
            <h2 className="lx-h2">Access, Not Exposure.</h2>
            <p className="lx-p">Works are not paraded. They are shown by invitation, in a room prepared for one guest and one conversation.</p>
            <Link className="lx-n lx-invite" to={INVITE_TO}>Request an invitation</Link>
          </div>
          <p className="lx-hint" aria-hidden="true">Move through the room.</p>
        </section>
      </main>

      {/* ── Philosophy ── */}
      <section className="lx-ivory lx-close" aria-label="Philosophy">
        <div className="lx-close-in">
          <h2 className="lx-final">Every Work Has a Story Worth Preserving.</h2>
          <p className="lx-coda">We exist to see that it is.</p>
        </div>
      </section>
    </div>
  );
}