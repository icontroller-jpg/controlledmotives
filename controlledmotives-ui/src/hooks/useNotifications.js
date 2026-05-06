import { useEffect, useState } from 'react';
import { api } from '../api';

export function useUnreadCount() {
  const [count, setCount] = useState(0);

  useEffect(() => {
    const fetchUnread = () => {
      api.get('/api/notifications/unread-count/', true)
        .then(res => setCount(res.unread_count ?? 0))
        .catch(err => console.log(err));
    };

    fetchUnread();
    const interval = setInterval(fetchUnread, 30000);

    return () => clearInterval(interval);
  }, []);

  return count;
}