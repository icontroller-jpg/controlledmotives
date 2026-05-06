import { useState, useEffect, useRef, useCallback } from 'react';
import api from '../api';
import './Moments.css';

const SEARCHES = [
  'painting artist', 'sculpture art', 'abstract painting', 'fashion art',
  'artist studio', 'fine art', 'digital art', 'art gallery', 'canvas painting', 'street art'
];

const FAKE_ARTISTS = [
  '@atelierNoir', '@lumina.arts', '@void.canvas', '@sable.studio', '@chromawave',
  '@inkdrift', '@auric.form', '@penumbra_art', '@solstice.ink', '@rawpigment'
];
const FAKE_CAPTIONS = [
  'every stroke is intentional ✦', 'the canvas never lies 🖤', 'art is the only truth',
  'creating in silence 🌙', 'color is emotion made visible', 'lost in the process ✦',
  'this one took everything out of me', 'for the ones who feel too much 🖤',
  'beauty in the unfinished', 'where does the art end and i begin',
];

const IconHeart = ({ filled }) => (
  <svg width="28" height="28" viewBox="0 0 24 24" fill={filled ? '#ff5e95' : 'none'} stroke={filled ? '#ff5e95' : 'white'} strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
    <path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z" />
  </svg>
);

const IconVolumeOn = () => (
  <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
    <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
    <path d="M19.07 4.93a10 10 0 0 1 0 14.14" />
    <path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
  </svg>
);

const IconVolumeOff = () => (
  <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
    <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
    <line x1="23" y1="9" x2="17" y2="15" />
    <line x1="17" y1="9" x2="23" y2="15" />
  </svg>
);

const IconShare = () => (
  <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
    <line x1="22" y1="2" x2="11" y2="13" />
    <polygon points="22 2 15 22 11 13 2 9 22 2" />
  </svg>
);

function useFlowers(initial) {
  const [count, setCount] = useState(initial);
  const [bloomed, setBloomed] = useState(false);
  const toggle = () => {
    setCount(c => bloomed ? c - 1 : c + 1);
    setBloomed(b => !b);
  };
  return { count, bloomed, toggle };
}

function ReelItem({ video, isActive }) {
  const videoRef = useRef();
  const { count, bloomed, toggle } = useFlowers(Math.floor(Math.random() * 48000) + 1000);
  const [muted, setMuted] = useState(true);

  useEffect(() => {
    if (!videoRef.current) return;
    if (isActive) {
      videoRef.current.play().catch(() => {});
    } else {
      videoRef.current.pause();
      videoRef.current.currentTime = 0;
    }
  }, [isActive]);

  const artist = FAKE_ARTISTS[video.id % FAKE_ARTISTS.length];
  const caption = FAKE_CAPTIONS[video.id % FAKE_CAPTIONS.length];
  const file = video.video_files?.find(f => f.quality === 'hd') || video.video_files?.[0];

  if (!file) return null;

  return (
    <div className="reel">
      {/* video + overlay clipped to frame */}
      <div className="reel__clip">
        <video
          ref={videoRef}
          src={file.link}
          className="reel__video"
          loop
          muted={muted}
          playsInline
          onClick={() => setMuted(m => !m)}
        />
        <div className="reel__overlay" />
      </div>

      <div className="reel__info">
        <div className="reel__artist">{artist}</div>
        <div className="reel__caption">{caption}</div>
        <div className="reel__tag">#{video.tags?.[0]?.name || 'art'}</div>
      </div>

      {/* actions overflow outside the frame on desktop */}
      <div className="reel__actions">
        <button className={`reel__action ${bloomed ? 'reel__action--bloomed' : ''}`} onClick={toggle}>
          <span className="reel__action-icon"><IconHeart filled={bloomed} /></span>
          <span className="reel__action-count">{count.toLocaleString()}</span>
        </button>

        <button className="reel__action" onClick={() => setMuted(m => !m)}>
          <span className="reel__action-icon">
            {muted ? <IconVolumeOff /> : <IconVolumeOn />}
          </span>
          <span className="reel__action-count">{muted ? 'muted' : 'on'}</span>
        </button>

        <button className="reel__action">
          <span className="reel__action-icon"><IconShare /></span>
          <span className="reel__action-count">share</span>
        </button>
      </div>

      <div className="reel__muted-hint" style={{ opacity: muted ? 1 : 0 }}>
        tap video for sound
      </div>
    </div>
  );
}

const MAX_RETRIES = 4;
const RETRY_DELAYS = [2000, 4000, 8000, 12000]; // ms between attempts

export default function Moments() {
  const [videos, setVideos] = useState([]);
  const [activeIndex, setActiveIndex] = useState(0);
  const [loading, setLoading] = useState(false);
  const [failed, setFailed] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [page, setPage] = useState(1);
  const [searchIndex, setSearchIndex] = useState(0);
  const containerRef = useRef();
  const sentinelRef = useRef();

  const fetchVideos = useCallback(async () => {
    if (loading || failed) return;
    setLoading(true);
    setRetrying(false);

    let attempt = 0;
    while (attempt <= MAX_RETRIES) {
      try {
        const query = SEARCHES[searchIndex % SEARCHES.length];
        const res = await fetch(`https://controlledmotives-jpg.onrender.com/api/pexels/videos/?query=${encodeURIComponent(query)}&per_page=10&page=${page}`);
        if (!res.ok) throw new Error(`API error ${res.status}`);
        const data = await res.json();
        setVideos(v => [...v, ...(data?.results?.videos || [])]);
        setPage(p => p + 1);
        setSearchIndex(i => i + 1);
        setLoading(false);
        return;
      } catch (e) {
        console.error(`Fetch attempt ${attempt + 1} failed:`, e);
        if (attempt < MAX_RETRIES) {
          setRetrying(true);
          await new Promise(r => setTimeout(r, RETRY_DELAYS[attempt]));
          attempt++;
        } else {
          setFailed(true);
          setLoading(false);
          return;
        }
      }
    }
  }, [loading, failed, page, searchIndex]);

  useEffect(() => { fetchVideos(); }, []);

  useEffect(() => {
    const reels = containerRef.current?.querySelectorAll('.reel');
    if (!reels?.length) return;
    const obs = new IntersectionObserver(entries => {
      entries.forEach(entry => {
        if (entry.isIntersecting) {
          const idx = Array.from(reels).indexOf(entry.target);
          setActiveIndex(idx);
        }
      });
    }, { threshold: 0.6 });
    reels.forEach(r => obs.observe(r));
    return () => obs.disconnect();
  }, [videos]);

  useEffect(() => {
    if (!sentinelRef.current) return;
    const obs = new IntersectionObserver(entries => {
      if (entries[0].isIntersecting) fetchVideos();
    }, { threshold: 0.1 });
    obs.observe(sentinelRef.current);
    return () => obs.disconnect();
  }, [fetchVideos]);

  return (
    <div className="moments-shell">
      <div className="moments-frame">
        <div className="moments" ref={containerRef}>
          {videos.map((video, i) => (
            <ReelItem key={`${video.id}-${i}`} video={video} isActive={i === activeIndex} />
          ))}
          <div ref={sentinelRef} className="moments__sentinel">
            {loading && !retrying && <div className="moments__loader">✦</div>}
            {retrying && <div className="moments__error">waking up server…</div>}
            {failed && <div className="moments__error">couldn't load videos</div>}
          </div>
        </div>
      </div>
    </div>
  );
}