import { useState, useEffect } from 'react';
import { api } from '../api';

const CACHE_KEY = 'cm_currency';
const CACHE_TTL_MS = 6 * 60 * 60 * 1000; // 6h, matches backend cache

export function useCurrency() {
  const [currency, setCurrency] = useState(() => {
    try {
      const cached = JSON.parse(localStorage.getItem(CACHE_KEY));
      if (cached && Date.now() - cached.fetchedAt < CACHE_TTL_MS) return cached;
    } catch {}
    return { currency: 'GBP', symbol: '£', rate: 1 };
  });

  useEffect(() => {
    let cached;
    try { cached = JSON.parse(localStorage.getItem(CACHE_KEY)); } catch {}
    if (cached && Date.now() - cached.fetchedAt < CACHE_TTL_MS) return;

    // CHANGED — was api.getUrl('/api/currency/detect/'), which routes
    // through get(path, auth=true, ...) unconditionally. That attaches
    // whatever access_token is sitting in localStorage, valid or not.
    // /api/currency/detect/ is @permission_classes([AllowAny]) on the
    // backend, but DRF/SimpleJWT authenticates the token *before*
    // AllowAny is ever consulted — a stale/expired token throws during
    // authentication and the view 401s regardless of the permission
    // class. get()'s 401 handler then tries a token refresh, and if
    // that also fails, throws "Session expired" straight into the
    // .catch(() => {}) below, silently. Net effect: any user with a
    // dead token in localStorage (logged out, expired session, or just
    // never logged in) was stuck on the GBP fallback forever with no
    // visible error anywhere. api.getCurrencyDetect() calls this
    // endpoint with auth explicitly off, matching what the endpoint
    // actually requires.
    api.getCurrencyDetect()
      .then((data) => {
        if (!data || !data.currency) {
          console.error('[useCurrency] detect returned no currency:', data);
          return;
        }
        const value = { ...data, fetchedAt: Date.now() };
        localStorage.setItem(CACHE_KEY, JSON.stringify(value));
        setCurrency(value);
      })
      .catch((err) => {
        // No longer silent — staying on the GBP fallback is fine, but
        // silently doing so with zero trace made this bug take four
        // rounds of debugging to actually locate. Keep this.
        console.error('[useCurrency] detect failed, staying on GBP fallback:', err);
      });
  }, []);

  const format = (gbpAmount) => {
    const converted = (parseFloat(gbpAmount) || 0) * (currency.rate || 1);
    return new Intl.NumberFormat(undefined, {
      style: 'currency',
      currency: currency.currency,
      maximumFractionDigits: 2,
    }).format(converted);
  };

  return { ...currency, format };
}