import { useState, useEffect } from 'react';
import './SplashScreen.css';

export default function SplashScreen({ onDone }) {
  const [fading, setFading] = useState(false);

  useEffect(() => {
    fetch('https://controlledmotives-jpg.onrender.com/api/home/').catch(() => {});
    const fadeTimer = setTimeout(() => setFading(true), 3000);
    const doneTimer = setTimeout(() => onDone(), 3700);
    return () => { clearTimeout(fadeTimer); clearTimeout(doneTimer); };
  }, [onDone]);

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

      {/* Bottom bar */}
      <div className="splash__bar-track">
        <div className="splash__bar" />
      </div>

    </div>
  );
}