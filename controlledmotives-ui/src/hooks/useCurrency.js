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

    api.getUrl('/api/currency/detect/')
      .then((data) => {
        const value = { ...data, fetchedAt: Date.now() };
        localStorage.setItem(CACHE_KEY, JSON.stringify(value));
        setCurrency(value);
      })
      .catch(() => {}); // silent — GBP default already showing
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