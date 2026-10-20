import { useState, useEffect, useRef, useMemo, useCallback } from 'react';
import { createPortal } from 'react-dom';

import {
  buildShareUrl,
  buildDisplayUrl,
  buildShareText,
  canNativeShare,
  copyToClipboard,
  downloadBlob,
  generateStoryImage,
  getSharerUsername,
  nativeShare,
  shareStoryImage,
  trackShare,
} from '../utils/share';

import './ShareButton.css';


// ─────────────────────────────────────────────────────────────────────────────
// Icons
// ─────────────────────────────────────────────────────────────────────────────

const Svg = ({ children, size = 18 }) => (
  <svg
    viewBox="0 0 24 24"
    width={size}
    height={size}
    fill="none"
    stroke="currentColor"
    strokeWidth="1.5"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    {children}
  </svg>
);

const IconShare = ({ size }) => (
  <Svg size={size}>
    <path d="M12 3v12" />
    <path d="M7.5 7.5 12 3l4.5 4.5" />
    <path d="M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7" />
  </Svg>
);

const IconInstagram = () => (
  <Svg>
    <rect x="3.5" y="3.5" width="17" height="17" rx="5" />
    <circle cx="12" cy="12" r="3.9" />
    <circle cx="17.2" cy="6.8" r="0.6" fill="currentColor" />
  </Svg>
);

const IconWhatsApp = () => (
  <Svg>
    <path d="M4 20l1.2-4.1A8 8 0 1 1 8.2 19L4 20z" />
    <path d="M9.2 8.8c.2 2.4 2.6 4.8 5 5l1.1-1.1-1.9-1-.8.7a3.6 3.6 0 0 1-1.7-1.7l.7-.8-1-1.9-1.4 1.8z" />
  </Svg>
);

const IconMore = () => (
  <Svg>
    <circle cx="5.5" cy="12" r="1.2" fill="currentColor" />
    <circle cx="12" cy="12" r="1.2" fill="currentColor" />
    <circle cx="18.5" cy="12" r="1.2" fill="currentColor" />
  </Svg>
);

const IconDownload = () => (
  <Svg>
    <path d="M12 4v11" />
    <path d="M7.5 11 12 15.5 16.5 11" />
    <path d="M5 20h14" />
  </Svg>
);

const IconCopy = () => (
  <Svg size={16}>
    <rect x="9" y="9" width="11" height="11" rx="2" />
    <path d="M5 15V6a2 2 0 0 1 2-2h9" />
  </Svg>
);

const IconCheck = () => (
  <Svg size={16}>
    <path d="M5 12.5 10 17.5 19 7" />
  </Svg>
);

const IconClose = () => (
  <Svg size={20}>
    <path d="M18 6 6 18M6 6l12 12" />
  </Svg>
);


// ─────────────────────────────────────────────────────────────────────────────
// Component
// ─────────────────────────────────────────────────────────────────────────────

/**
 * <ShareButton
 *   kind="artwork" | "post" | "profile"
 *   id={artwork.id}                 // artwork / post
 *   username="walter"               // profile
 *   title="Blue Study"              // artwork/post title (profile: ignored)
 *   artistName="Jane Doe"
 *   imageUrl="https://…/cover.jpg"  // optional; artwork image or avatar
 *   variant="button" | "icon" | "pill"
 *   // Optional controlled mode (e.g. opened from the owner's ⋮ menu):
 *   hideTrigger open={isOpen} onOpenChange={setIsOpen}
 * />
 */
export default function ShareButton({
  kind = 'artwork',
  id,
  username,
  title,
  artistName,
  imageUrl,
  variant = 'button',
  label = 'Share',
  className = '',
  open: controlledOpen,
  onOpenChange,
  hideTrigger = false,
}) {
  const isControlled = controlledOpen !== undefined;
  const [innerOpen, setInnerOpen] = useState(false);
  const open = isControlled ? !!controlledOpen : innerOpen;
  const setOpen = useCallback(
    (value) => {
      if (!isControlled) setInnerOpen(value);
      if (onOpenChange) onOpenChange(value);
    },
    [isControlled, onOpenChange]
  );
  const [busy, setBusy] = useState(null);
  const [status, setStatus] = useState(null); // { tone, text }
  const [copied, setCopied] = useState(false);

  const triggerRef = useRef(null);
  const sheetRef = useRef(null);
  const inputRef = useRef(null);
  const storyRef = useRef({ key: null, promise: null });
  const mountedRef = useRef(true);
  const copiedTimer = useRef(null);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      clearTimeout(copiedTimer.current);
    };
  }, []);


  // Resolve what we're sharing. Bad/missing ids → render nothing, never crash.
  const target = useMemo(() => {
    try {
      const displayUrl = buildDisplayUrl({ kind, id, username });
      const shareTitle = kind === 'profile' ? artistName || username : title || 'Untitled';
      return {
        displayUrl,
        shareTitle,
        subtitle: kind === 'profile' ? (username ? `@${username}` : '') : artistName || '',
        text: buildShareText({ kind, title: shareTitle, artistName: kind === 'profile' ? shareTitle : artistName }),
      };
    } catch (err) {
      if (typeof console !== 'undefined') console.warn('[ShareButton] hidden:', err.message);
      return null;
    }
  }, [kind, id, username, title, artistName]);

  const sharer = open ? getSharerUsername() : null;

  const urlFor = useCallback(
    (channel) => buildShareUrl({ kind, id, username, channel }),
    [kind, id, username]
  );


  // Build the story image ahead of time so the tap → navigator.share() call keeps its
  // user-activation (browsers reject navigator.share after a slow async gap).
  const ensureStory = useCallback(() => {
    const key = [kind, id, username, target?.shareTitle, target?.subtitle, imageUrl].join('|');
    if (storyRef.current.key !== key || !storyRef.current.promise) {
      storyRef.current.key = key;
      storyRef.current.promise = generateStoryImage({
        kind,
        title: target.shareTitle,
        subtitle: target.subtitle,
        imageUrl,
        displayUrl: target.displayUrl,
      }).catch((err) => {
        storyRef.current = { key: null, promise: null };
        throw err;
      });
    }
    return storyRef.current.promise;
  }, [kind, id, username, imageUrl, target]);

  useEffect(() => {
    if (open && target) ensureStory().catch(() => {});
  }, [open, target, ensureStory]);


  const close = useCallback(() => {
    setOpen(false);
    setStatus(null);
    setBusy(null);
    // return focus to the trigger
    setTimeout(() => triggerRef.current?.focus?.(), 0);
  }, [setOpen]);


  // Escape / focus trap. Capture phase + stopPropagation so Escape closes only
  // the share sheet, not an artwork modal underneath it.
  useEffect(() => {
    if (!open) return undefined;

    const onKey = (event) => {
      if (event.key === 'Escape') {
        event.stopPropagation();
        close();
        return;
      }
      if (event.key === 'Tab' && sheetRef.current) {
        const nodes = sheetRef.current.querySelectorAll(
          'button:not([disabled]), input, [href], [tabindex]:not([tabindex="-1"])'
        );
        if (!nodes.length) return;
        const first = nodes[0];
        const last = nodes[nodes.length - 1];
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }
    };

    document.addEventListener('keydown', onKey, true);
    const t = setTimeout(() => sheetRef.current?.querySelector('button')?.focus?.(), 30);
    return () => {
      document.removeEventListener('keydown', onKey, true);
      clearTimeout(t);
    };
  }, [open, close]);


  if (!target) return null;


  // ── actions ────────────────────────────────────────────────────────────────

  const record = (channel) => trackShare({ kind, id, username, channel });

  const run = async (channel, fn) => {
    if (busy) return;
    setBusy(channel);
    setStatus(null);
    try {
      const result = await fn();
      if (!mountedRef.current) return;
      if (result?.status === 'cancelled') return;
      if (result?.status !== 'failed') record(channel);
      if (result?.message) {
        setStatus({ tone: result.status === 'failed' ? 'error' : 'success', text: result.message });
      }
    } catch (err) {
      if (typeof console !== 'undefined') console.error('[ShareButton]', err);
      if (mountedRef.current) {
        setStatus({
          tone: 'error',
          text: 'Something went wrong. You can still copy the link below.',
        });
      }
    } finally {
      if (mountedRef.current) setBusy(null);
    }
  };

  const storyAction = (channel, appTarget) =>
    run(channel, async () => {
      const { blob, imageIncluded, filename } = await ensureStory();
      const result = await shareStoryImage({
        target: appTarget,
        blob,
        filename,
        title: target.shareTitle,
        text: target.text,
        url: urlFor(channel),
      });
      if (!imageIncluded && result.status !== 'cancelled' && result.status !== 'failed') {
        result.message = `${result.message} (Artwork preview couldn’t be embedded, so a branded card was used.)`;
      }
      return result;
    });

  const onInstagram = () => storyAction('instagram_story', 'instagram');
  const onWhatsApp = () => storyAction('whatsapp_status', 'whatsapp');

  const onNative = () =>
    run('native', async () => {
      const res = await nativeShare({
        title: target.shareTitle,
        text: target.text,
        url: urlFor('native'),
      });
      if (res === 'shared') return { status: 'shared', message: 'Shared.' };
      if (res === 'cancelled') return { status: 'cancelled' };
      return { status: 'failed', message: 'Sharing isn’t available here. Copy the link instead.' };
    });

  const onDownload = () =>
    run('download', async () => {
      const { blob, filename } = await ensureStory();
      return downloadBlob(blob, filename)
        ? { status: 'saved', message: 'Story image saved.' }
        : { status: 'failed', message: 'Couldn’t save the image on this device.' };
    });

  const onCopy = async () => {
    const link = urlFor('copy');
    const ok = await copyToClipboard(link);
    if (!mountedRef.current) return;
    if (ok) {
      setCopied(true);
      setStatus({ tone: 'success', text: 'Link copied.' });
      record('copy');
      clearTimeout(copiedTimer.current);
      copiedTimer.current = setTimeout(() => mountedRef.current && setCopied(false), 2200);
    } else {
      setStatus({ tone: 'error', text: 'Couldn’t copy automatically — the link is selected, press and copy.' });
      inputRef.current?.focus();
      inputRef.current?.select();
    }
  };

  const openSheet = (event) => {
    event.stopPropagation();
    setOpen(true);
  };

  const stop = (event) => event.stopPropagation();


  // ── render ─────────────────────────────────────────────────────────────────

  const triggerClass = `cm-share cm-share--${variant} ${className}`.trim();

  const sheet = open
    ? createPortal(
        <div
          className="cm-share__backdrop"
          onClick={(event) => {
            event.stopPropagation();
            close();
          }}
        >
          <div
            ref={sheetRef}
            className="cm-share__sheet"
            role="dialog"
            aria-modal="true"
            aria-labelledby="cm-share-title"
            onClick={stop}
            onMouseDown={stop}
            onTouchStart={stop}
          >
            <div className="cm-share__grab" aria-hidden="true" />

            <div className="cm-share__head">
              <h2 id="cm-share-title" className="cm-share__heading">
                Share
              </h2>
              <button className="cm-share__close" onClick={close} aria-label="Close share menu">
                <IconClose />
              </button>
            </div>

            <div className="cm-share__preview">
              {imageUrl && (
                <img
                  className="cm-share__thumb"
                  src={imageUrl}
                  alt=""
                  onError={(e) => {
                    e.currentTarget.style.display = 'none';
                  }}
                />
              )}
              <div className="cm-share__preview-text">
                <p className="cm-share__preview-title">{target.shareTitle}</p>
                {target.subtitle && <p className="cm-share__preview-sub">{target.subtitle}</p>}
              </div>
            </div>

            <div className="cm-share__actions">
              <button className="cm-share__action" onClick={onInstagram} disabled={!!busy}>
                <span className="cm-share__action-icon"><IconInstagram /></span>
                <span className="cm-share__action-text">
                  <span className="cm-share__action-label">Instagram Stories</span>
                  <span className="cm-share__action-sub">
                    {busy === 'instagram_story' ? 'Preparing…' : 'Vertical story card with link'}
                  </span>
                </span>
              </button>

              <button className="cm-share__action" onClick={onWhatsApp} disabled={!!busy}>
                <span className="cm-share__action-icon"><IconWhatsApp /></span>
                <span className="cm-share__action-text">
                  <span className="cm-share__action-label">WhatsApp Status</span>
                  <span className="cm-share__action-sub">
                    {busy === 'whatsapp_status' ? 'Preparing…' : 'Pick “Status” in your share sheet'}
                  </span>
                </span>
              </button>

              {canNativeShare() && (
                <button className="cm-share__action" onClick={onNative} disabled={!!busy}>
                  <span className="cm-share__action-icon"><IconMore /></span>
                  <span className="cm-share__action-text">
                    <span className="cm-share__action-label">More options</span>
                    <span className="cm-share__action-sub">Messages, email, other apps</span>
                  </span>
                </button>
              )}

              <button className="cm-share__action" onClick={onDownload} disabled={!!busy}>
                <span className="cm-share__action-icon"><IconDownload /></span>
                <span className="cm-share__action-text">
                  <span className="cm-share__action-label">Save story image</span>
                  <span className="cm-share__action-sub">
                    {busy === 'download' ? 'Preparing…' : '1080 × 1920 PNG'}
                  </span>
                </span>
              </button>
            </div>

            <div className="cm-share__link">
              <label className="cm-share__link-label" htmlFor="cm-share-link">
                {sharer ? `Your referral link · @${sharer}` : 'Link'}
              </label>
              <div className="cm-share__link-row">
                <input
                  id="cm-share-link"
                  ref={inputRef}
                  className="cm-share__link-input"
                  readOnly
                  value={urlFor('copy')}
                  onFocus={(e) => e.currentTarget.select()}
                />
                <button className="cm-share__copy" onClick={onCopy}>
                  {copied ? <IconCheck /> : <IconCopy />}
                  <span>{copied ? 'Copied' : 'Copy'}</span>
                </button>
              </div>
            </div>

            <p
              className={`cm-share__status ${status ? `cm-share__status--${status.tone}` : ''}`}
              role="status"
              aria-live="polite"
            >
              {status?.text || ''}
            </p>
          </div>
        </div>,
        document.body
      )
    : null;

  return (
    <>
      {!hideTrigger && (
        <button
          ref={triggerRef}
          type="button"
          className={triggerClass}
          onClick={openSheet}
          aria-haspopup="dialog"
          aria-label={variant === 'icon' ? 'Share' : undefined}
        >
          <IconShare size={variant === 'icon' ? 16 : 15} />
          {variant !== 'icon' && <span>{label}</span>}
        </button>
      )}
      {sheet}
    </>
  );
}