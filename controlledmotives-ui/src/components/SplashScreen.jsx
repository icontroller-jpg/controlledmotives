import { useState, useEffect, useRef } from 'react';
import './SplashScreen.css';

// Brand moment is kept short. The splash ends when the first data request has
// settled, but never before MIN_MS (so it doesn't flash) and never after
// MAX_MS (so a slow API can't hold the visitor on it).
const MIN_MS  = 1200;
const MAX_MS  = 2500;
const FADE_MS = 600;   // matches the opacity transition in SplashScreen.css
const SEEN_KEY = 'cm_splash_seen';

const alreadySeen = () => {
  try { return sessionStorage.getItem(SEEN_KEY) === '1'; } catch { return false; }
};

export default function SplashScreen({ onDone }) {
  const [skip] = useState(alreadySeen);
  const [fading, setFading] = useState(false);

  // App passes an inline arrow, so keep the latest in a ref instead of
  // restarting the timers whenever the parent re-renders.
  const doneRef = useRef(onDone);
  doneRef.current = onDone;

  useEffect(() => {
    if (skip) {
      doneRef.current();
      return undefined;
    }

    try { sessionStorage.setItem(SEEN_KEY, '1'); } catch { /* private mode */ }

    let finished = false;
    let fadeTimer;
    let doneTimer;
    const started = Date.now();

    const finish = () => {
      if (finished) return;
      finished = true;
      setFading(true);
      doneTimer = setTimeout(() => doneRef.current(), FADE_MS);
    };

    // Warm the home request and end the splash as soon as it settles.
    const warm = fetch('https://api.controlledmotives.com/api/home/')
      .catch(() => {});

    warm.then(() => {
      const wait = Math.max(MIN_MS - (Date.now() - started), 0);
      fadeTimer = setTimeout(finish, wait);
    });

    // Hard cap, whatever the network does.
    const capTimer = setTimeout(finish, MAX_MS);

    return () => {
      clearTimeout(fadeTimer);
      clearTimeout(doneTimer);
      clearTimeout(capTimer);
    };
  }, [skip]);

  if (skip) return null;

  return (
    <div className={`splash${fading ? ' splash--fading' : ''}`}>

      {/* Noise texture overlay */}
      <div className="splash__noise" />

      {/* Subtle vignette */}
      <div className="splash__vignette" />

      {/* Center content */}
      <div className="splash__inner">

        {/* CONTROLLED wordmark */}
        <div className="splash__wordmark-wrap">
          <span className="splash__controlled">controlled</span>
          <span className="splash__dot">.</span>
        </div>

        {/* motives */}
        <span className="splash__motives">motives</span>

        {/* Tagline */}
        <div className="splash__tagline">
          <span>deep</span>
          <span>content</span>
        </div>
      </div>

      {/* Bottom bar — duration follows MIN_MS instead of the old 3 s in the CSS */}
      <div className="splash__bar-track">
        <div className="splash__bar" style={{ animationDuration: `${MIN_MS}ms` }} />
      </div>

    </div>
  );
}