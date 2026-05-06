import { useEffect, useState } from 'react';
import { api } from '../api';

export function useUnreadCount() {
  const [count, setCount] = useState(0);

  useEffect(() => {
    const fetchUnread = () => {
      const token = localStorage.getItem('access_token');
      if (!token) return;

      api.getUnreadCount()
        .then(res => setCount(res.unread_count ?? 0))
        .catch(() => {});
    };

    fetchUnread();
    const interval = setInterval(fetchUnread, 30000);
    return () => clearInterval(interval);
  }, []);

  return count;
}