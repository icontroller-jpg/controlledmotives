import { useQuery } from '@tanstack/react-query';
import { api } from '../api';

export function useNotificationCount(isLoggedIn) {
  return useQuery({
    queryKey: ['unread-count'],
    queryFn: async () => {
      const res = await api.getUnreadCount();
      return res.unread_count ?? 0;
    },
    enabled: !!isLoggedIn,
    staleTime: 30000,
    refetchInterval: 60000, // safe rate (NO 429 spam)
    refetchOnWindowFocus: false,
  });
}