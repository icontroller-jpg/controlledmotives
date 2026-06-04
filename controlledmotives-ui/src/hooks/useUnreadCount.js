import { useEffect, useState } from 'react';
import { api } from '../api';

export function useUnreadCount() {
  const [count, setCount] = useState(0);

  useEffect(() => {
    let active = true;

    const fetchUnread = () => {
      const token = localStorage.getItem('access_token');
      if (!token) {
        setCount(0);
        return;
      }

      api.getUnreadCount()
        .then(res => {
          if (active) setCount(res.unread_count ?? 0);
        })
        .catch(() => {});
    };

    fetchUnread();
    const interval = setInterval(fetchUnread, 30000);

    return () => {
      active = false;
      clearInterval(interval);
    };
  }, []);

  return count;
}